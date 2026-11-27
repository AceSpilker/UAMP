// 404（页面不存在）页的逻辑：两个错误页共用同一份，见上一级的 useErrorPage.ts。
import {useErrorPage, type ErrorPageState} from '../useErrorPage'

export type NotFoundPageState = ErrorPageState

export const useNotFound = useErrorPage
