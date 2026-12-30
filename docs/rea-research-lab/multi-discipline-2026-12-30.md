# 从申请方向到专业筛选

2026 年 12 月 30 日接管基线为 8eed013。正式站首页和该提交的 Pages 构建首页逐字节一致。服务入口为 operalab.art。Pages 使用同一个构建动作，运营面板与站点统计另有 Cloudflare 配置。

## 从主办方页面得到的设计规则

- [Opera Lucca 申请](https://www.operalucca.org/apply)将声乐、钢琴普通申请和奖学金试演分开。报名日期可以共用，视频、推荐信与奖学金不能共用。在一张卡片上列出各方向，并在申请清单保留活动 ID。
- [Amigdala 线上赛](https://www.amigdalainternationalcompetition.it/regulation/)和[现场赛](https://www.amigdalainternationalcompetition.it/info-amigdala-international-music-competition-memorial-giuseppe-raciti-live/)有各自的日程和申请表。各自保留原 ID。第 6 组的四手联弹可以参赛，主办方提供的伴奏员不参与评奖。
- [斯波莱托招聘](https://tls-belli.it/lavora-con-noi/)同时包含歌剧排练与演出伴奏。合同可能延长不代表延长报名。用简章中的断字和续期表述测试复核器。
- [博洛尼亚硕士课程](https://consbo.it/insegnamenti/maestro-collaboratore-biennio/)的教学目标、[年度招生](https://consbo.it/iscriviti/ammissioni/)和分专业考试安排分别核对。课程入口在学校详情中，不为专业目录创建截止日期。
- [佩鲁贾钢琴项目](https://musicfestperugia.net/piano-program/)分两期，共用一个申请入口。显示两个区间，注明早申与常规费用，星期冲突保留提示。
- [多伦多大学音乐学院目录](https://archive.org/details/31761034234963)分离作品、出版信息与文件权限。钢琴独奏只处理目录元数据，原站链接独立于已核验 PDF。读谱提示保留原有手记入口。

## 维护与回归

旧机会缺少 disciplines 时沿用 vocal。扩展时同步 disciplines.py 规则和 edition.js 标签。tracks 的专业必须是父记录的子集。一个方向可以覆盖多个专业。方向未注明的时间继承公共时间，按当前专业取下一个有效截止日，最后一个方向过期后再归档。新专业不要填声部。普通学校目录没有分专业招生证据时只提供学校参考。日期精确到日时不猜测时分。

继续使用意大利发现、课程发现、官方发布、每日资料与覆盖率任务。discipline_coverage 的 tracked_read / tracked 仅统计已知终端 URL 的读取率。专业可能重叠。公开社交索引只产生线索。正式收录仍需回到主办方。声乐周报只向原订阅范围提供适用项目。

运行 python -m unittest discover -s tests、node --test tests/test_*.js，以及已有的响应式浏览器检查。请使用新建目录运行生产构建，静态详情和反馈组件由构建生成。若需回退，保留上线后新采集的数据和人工确认，逐项核对原有活动 ID 与证据。
