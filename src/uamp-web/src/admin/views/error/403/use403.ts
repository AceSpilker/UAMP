// 403（没有权限）页的逻辑：两个错误页共用同一份，见上一级的 useErrorPage.ts。
import {useErrorPage, type ErrorPageState} from '../useErrorPage'

export type ForbiddenPageState = ErrorPageState

export const useForbidden = useErrorPage
