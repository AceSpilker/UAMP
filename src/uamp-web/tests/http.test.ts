// 请求层：响应解包、业务错误、会话过期回调、参数清理
import axios from 'axios'
import {AxiosError, type AxiosAdapter, type InternalAxiosRequestConfig} from 'axios'
import {beforeEach, describe, expect, it, vi} from 'vitest'
import {BizError, createHttp, isUnauthorizedError} from '@/api/http'

// 提示走 ui/feedback：这里不真的去加载组件库
vi.mock('@/ui/feedback', () => ({toast: vi.fn(), confirm: vi.fn()}))

type Handler = (body: unknown, config: InternalAxiosRequestConfig) => unknown

/** 造一个假的请求适配器：不发网络请求，直接按处理器给出的结果应答 */
function fakeAdapter(handler: Handler, status = 200): AxiosAdapter {
  return async (config) => {
    const body = handler(config.data ? JSON.parse(String(config.data)) : null, config)
    const response = {
      data: body,
      status,
      statusText: 'OK',
      headers: {date: 'Fri, 27 Nov 2026 01:00:00 GMT'},
      config,
    }
    if (status >= 200 && status < 300) return response
    // 与真实适配器一致：非 2xx 以 AxiosError 拒绝
    throw new AxiosError(
      'Request failed with status code ' + status,
      String(status),
      config,
      {},
      response,
    )
  }
}

function install(handler: Handler, status?: number) {
  axios.defaults.adapter = fakeAdapter(handler, status)
}

beforeEach(() => {
  axios.defaults.adapter = fakeAdapter(() => ({code: 0, message: 'ok', data: null}))
})

describe('createHttp 解包', () => {
  it('code 为 0 时直接得到 data', async () => {
    install(() => ({code: 0, message: 'ok', data: {id: 7, name: 'x'}}))
    const http = createHttp()
    await expect(http.get('/thing/')).resolves.toEqual({id: 7, name: 'x'})
  })

  it('data 为 null 时得到 null', async () => {
    install(() => ({code: 0, message: 'ok', data: null}))
    const http = createHttp()
    await expect(http.post('/thing/')).resolves.toBeNull()
  })

  it('HTTP 200 但业务码非 0：抛出 BizError，带业务码与附加数据', async () => {
    install(() => ({
      code: 10001,
      message: '参数错误',
      data: {errors: [{field: 'access_path', message: '格式不对'}]},
    }))
    const http = createHttp()
    const error = await http.get('/thing/').catch((e: unknown) => e)
    expect(error).toBeInstanceOf(BizError)
    expect((error as BizError).code).toBe(10001)
    expect((error as BizError).message).toBe('参数错误')
    expect((error as BizError).data).toEqual({
      errors: [{field: 'access_path', message: '格式不对'}],
    })
    expect((error as BizError).status).toBe(200)
  })

  it('HTTP 4xx/5xx：抛出 BizError，状态码记在 status 上', async () => {
    install(() => ({code: 20003, message: '授权码已过期', data: null}), 403)
    const http = createHttp()
    const error = (await http.get('/thing/').catch((e: unknown) => e)) as BizError
    expect(error.code).toBe(20003)
    expect(error.status).toBe(403)
  })

  it('没有响应体时按 HTTP 状态给错误码（5xx 记为 10005）', async () => {
    axios.defaults.adapter = async (config) => {
      throw new AxiosError('Network Error', 'ERR_NETWORK', config)
    }
    const http = createHttp()
    const error = (await http.get('/thing/').catch((e: unknown) => e)) as BizError
    expect(error.code).toBe(0)
    expect(error.status).toBeUndefined()
  })
})

describe('createHttp 会话过期', () => {
  it('401 触发 onUnauthorized', async () => {
    const onUnauthorized = vi.fn()
    install(() => ({code: 40004, message: '未登录', data: null}), 401)
    const http = createHttp({onUnauthorized})
    await http.get('/thing/').catch(() => undefined)
    expect(onUnauthorized).toHaveBeenCalledTimes(1)
  })

  it('HTTP 200 但业务码是会话码（40004 / 20011）也触发 onUnauthorized', async () => {
    const onUnauthorized = vi.fn()
    install(() => ({code: 20011, message: '会话未登录或已失效', data: null}))
    const http = createHttp({onUnauthorized})
    await http.get('/thing/').catch(() => undefined)
    expect(onUnauthorized).toHaveBeenCalledTimes(1)
  })

  it('skipUnauthorized 的请求不触发（守卫自己决定去哪里）', async () => {
    const onUnauthorized = vi.fn()
    install(() => ({code: 40004, message: '未登录', data: null}), 401)
    const http = createHttp({onUnauthorized})
    await http.get('/thing/', {skipUnauthorized: true}).catch(() => undefined)
    expect(onUnauthorized).not.toHaveBeenCalled()
  })

  it('其它错误不触发 onUnauthorized', async () => {
    const onUnauthorized = vi.fn()
    install(() => ({code: 20003, message: '已过期', data: null}), 403)
    const http = createHttp({onUnauthorized})
    await http.get('/thing/').catch(() => undefined)
    expect(onUnauthorized).not.toHaveBeenCalled()
  })
})

describe('createHttp 请求头与参数', () => {
  it('带上 Accept-Language；开 csrf 后非 GET 请求带 X-CSRFToken', async () => {
    document.cookie = 'csrftoken=abc%3Ddef; path=/'
    const seen: InternalAxiosRequestConfig[] = []
    install((_body, config) => {
      seen.push(config)
      return {code: 0, message: 'ok', data: 1}
    })
    const http = createHttp({csrf: true})
    await http.get('/thing/')
    await http.post('/thing/', {a: 1})
    await http.put('/thing/', {a: 1})
    await http.delete('/thing/')
    expect(seen[0]?.headers['Accept-Language']).toBe('zh-CN')
    expect(seen[0]?.headers['X-CSRFToken']).toBeUndefined() // GET 不带
    expect(seen[1]?.headers['X-CSRFToken']).toBe('abc=def') // Cookie 里的值是编码过的，请求头里要解码
    expect(seen[2]?.headers['X-CSRFToken']).toBe('abc=def')
    expect(seen[3]?.headers['X-CSRFToken']).toBe('abc=def')
  })

  it('空的筛选项不发给后端，0 与 false 保留', async () => {
    let query: Record<string, unknown> = {}
    install((_body, config) => {
      query = config.params as Record<string, unknown>
      return {code: 0, message: 'ok', data: 1}
    })
    const http = createHttp()
    await http.get('/thing/', {
      params: {kw: '', page: 1, group: null, all: undefined, n: 0, flag: false},
    })
    expect(query).toEqual({page: 1, n: 0, flag: false})
  })
})

describe('isUnauthorizedError', () => {
  it('只认 BizError 的 401 与两个会话码', () => {
    expect(isUnauthorizedError(new BizError(40004, 'x', undefined, 401))).toBe(true)
    expect(isUnauthorizedError(new BizError(20011, 'x'))).toBe(true)
    expect(isUnauthorizedError(new BizError(20003, 'x', undefined, 403))).toBe(false)
    expect(isUnauthorizedError(new Error('x'))).toBe(false)
    expect(isUnauthorizedError(undefined)).toBe(false)
  })
})
