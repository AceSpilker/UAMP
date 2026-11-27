// 断点在 JS（useResponsive.ts）与 SCSS（_breakpoints.scss）里各写了一份，改动时要一起改：这里保证两处数值一致
import {readFileSync} from 'node:fs'
import {join} from 'node:path'
import {describe, expect, it} from 'vitest'
import {MOBILE_MAX, TABLET_MAX} from '@/composables/useResponsive'

const scss = readFileSync(join(process.cwd(), 'src/styles/_breakpoints.scss'), 'utf8')

describe('断点', () => {
  it('JS 与 SCSS 用同一组数值', () => {
    expect(scss).toMatch(new RegExp(`\\$mobile-max:\\s*${MOBILE_MAX}px`))
    expect(scss).toMatch(new RegExp(`\\$tablet-max:\\s*${TABLET_MAX}px`))
  })

  it('两个 mixin 都在', () => {
    expect(scss).toMatch(/@mixin\s+tablet-down/)
    expect(scss).toMatch(/@mixin\s+mobile/)
  })
})
