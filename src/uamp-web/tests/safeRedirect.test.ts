// 回跳地址校验：只接受站内相对路径，挡住开放重定向
import {describe, expect, it} from 'vitest'
import {isSpaPath, safeRedirect} from '@/portal/utils/redirect'
import {safeAdminPath, safeAdminRedirect} from '@/admin/utils/redirect'

describe('safeRedirect', () => {
  it('接受以单个 / 开头的站内路径', () => {
    expect(safeRedirect('/data/list')).toBe('/data/list')
    expect(safeRedirect('/portal?x=1')).toBe('/portal?x=1')
    expect(safeRedirect('/')).toBe('/')
  })

  it('拒绝协议相对地址 // 与 /\\', () => {
    expect(safeRedirect('//evil.example.com')).toBeNull()
    expect(safeRedirect('/\\evil.example.com')).toBeNull()
  })

  it('拒绝带协议的外部地址与非站内路径', () => {
    expect(safeRedirect('https://evil.example.com')).toBeNull()
    expect(safeRedirect('javascript:alert(1)')).toBeNull()
    expect(safeRedirect('data/list')).toBeNull()
  })

  it('拒绝包含反斜杠或控制字符的地址', () => {
    expect(safeRedirect('/a\\b')).toBeNull()
    expect(safeRedirect('/a\nb')).toBeNull()
    expect(safeRedirect('/a\u0000b')).toBeNull()
    expect(safeRedirect('/\tevil')).toBeNull()
  })

  it('空值返回 null', () => {
    expect(safeRedirect('')).toBeNull()
    expect(safeRedirect(null)).toBeNull()
    expect(safeRedirect(undefined)).toBeNull()
  })
})

describe('isSpaPath', () => {
  it('门户与后台是前端自己的页面', () => {
    expect(isSpaPath('/')).toBe(true)
    expect(isSpaPath('/portal')).toBe(true)
    expect(isSpaPath('/portal/')).toBe(true)
    expect(isSpaPath('/portal?forbidden=%2Fx')).toBe(true)
    expect(isSpaPath('/admin')).toBe(true)
    expect(isSpaPath('/admin/login?redirect=%2Fadmin%2Fapp%2Flist')).toBe(true)
  })

  it('应用的地址不是前端路由', () => {
    expect(isSpaPath('/data/list')).toBe(false)
    expect(isSpaPath('/administrator/')).toBe(false)
    expect(isSpaPath('https://x.example.com/admin')).toBe(false)
  })
})

describe('safeAdminRedirect', () => {
  it('只接受 /admin/ 下的页面', () => {
    expect(safeAdminRedirect('/admin/app/list?kw=a')).toBe('/admin/app/list?kw=a')
    expect(safeAdminRedirect('/admin')).toBe('/admin')
    expect(safeAdminRedirect('/')).toBeNull()
    expect(safeAdminRedirect('/portal')).toBeNull()
    expect(safeAdminRedirect('/administrator')).toBeNull()
    expect(safeAdminRedirect('//evil.example.com/admin')).toBeNull()
    expect(safeAdminRedirect('/admin\\evil')).toBeNull()
  })

  it('登录页自己不能作为登录后的去向', () => {
    expect(safeAdminRedirect('/admin/login')).toBeNull()
    expect(safeAdminRedirect('/admin/login?redirect=%2Fadmin')).toBeNull()
  })

  it('safeAdminPath 只看前缀，不排除登录页', () => {
    expect(safeAdminPath('/admin/login')).toBe('/admin/login')
  })
})
