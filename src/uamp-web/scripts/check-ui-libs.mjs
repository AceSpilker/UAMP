// 两套组件库的隔离检查（构建的第一步）：
//   Pc*.vue 与 pc/ 目录下不能出现 Vant 组件（<van-）、不能 import 'vant'；
//   Mobile*.vue 与 mobile/ 目录下不能出现 Element Plus 组件（<el-）、不能 import 'element-plus'；
//   common/ 目录下是两端共用的组件，哪一套组件库都可能没加载：不能出现两套组件，也不能引用它们的变量（--el-、--van-）。
import {readdirSync, readFileSync, statSync} from 'node:fs'
import {join} from 'node:path'

const ROOT = 'src'
const files = []
const walk = (dir) =>
  readdirSync(dir).forEach((name) => {
    const p = join(dir, name)
    if (statSync(p).isDirectory()) walk(p)
    else if (p.endsWith('.vue')) files.push(p)
  })
walk(ROOT)

const problems = []
for (const file of files) {
  const code = readFileSync(file, 'utf8')
  const mobile = /(^|\/)Mobile[^/]*\.vue$/.test(file) || /(^|\/)mobile\//.test(file)
  const pc = /(^|\/)Pc[^/]*\.vue$/.test(file) || /(^|\/)pc\//.test(file)
  if (mobile && (/<el-[\w-]/.test(code) || /from ['"]element-plus/.test(code))) {
    problems.push(`${file}：手机视图里用了 Element Plus`)
  }
  if (pc && (/<van-[\w-]/.test(code) || /from ['"]vant['"]/.test(code)))
    problems.push(`${file}：PC 视图里用了 Vant`)
  const common = /(^|\/)common\//.test(file)
  if (
    common &&
    (/<(el|van)-[\w-]/.test(code) ||
      /from ['"](element-plus|vant)['"]/.test(code) ||
      /--(el|van)-/.test(code))
  ) {
    problems.push(`${file}：两端共用的组件依赖了组件库（组件或变量）`)
  }
}

if (problems.length > 0) {
  console.error(problems.join('\n'))
  process.exit(1)
}
console.log(`组件库隔离检查通过（${files.length} 个文件）`)
