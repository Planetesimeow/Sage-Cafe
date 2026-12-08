# 鼠尾草咖啡厅

演示与测试使用项目名录里的大学、专业和招生路线。学校与专业从 `public/directory-data.js` 选取，校方要求和日程从 `public/directory-routes.js` 读取。体验考生的成绩、练习和个人安排可以模拟，并标明是示例。

## 开发与发布

新功能先建 `feature/` 分支，本地验证通过后写明提交内容，推送到 GitHub 仓库 `Planetesimeow/Sage-Cafe` 的同名分支。原在线站点的部署由创作者另行发起。

服务端代码在 `sage_cafe/`，招生资料与证据在 `admissions/`。从仓库根目录运行 `python3 -B -m unittest discover -s tests -p 'test_*.py'` 和 `node --test tests/*.test.mjs`。容器验收使用临时账号和独立数据卷，运行 `python3 scripts/check_cloud.py`。

发布分支使用 `release/版本号`，对应的附注标签使用同一版本号。版本记录在 `CHANGELOG.md`。个人手帐留在 `var/`，本机导出和预览放在 `artifacts/`。
