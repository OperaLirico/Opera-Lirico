// Public facts only. Keep the candidate pools, unverified profiles and raw page extracts out.
import { readFileSync, existsSync } from 'node:fs';
import { createHash } from 'node:crypto';
import edition from '../edition.js';

// The archived, rights-checked source records retain their original file URLs.
export const sourceBase = 'https://operalirico.github.io/Opera-Lirico/';
export const base = readFileSync(new URL('../public-base.txt', import.meta.url), 'utf8').trim();
if (![sourceBase, 'https://operalab.art/'].includes(base)) throw Error('Unexpected public base URL');
const { trusted, safeLink, day, auditionText } = edition.Opera;
const feed = name => JSON.parse(readFileSync('data/'+name+'.json', 'utf8'));
// Only project the user-facing decision. Never publish raw watcher records or diagnostics.
const checks = new Map(feed('italy_catalog_watch').records.map(r=>[r.id,r]));
export function listingFeed(name) {
  const data=feed(name);
  if(name==='conservatori_manual'){
    for(const p of data.programs||[]){
      const check=checks.get(p.id);
      if(check?.hold||check?.needs_confirmation)p.confirmation_required=true;
    }
    return data;
  }
  for (const item of data.items) {
    const watch=checks.get(item.id);
    if(item.deadline_conflict || item.publication_status!=='published')continue;
    if(watch?.hold || watch?.needs_confirmation){
      item.confirmation_required=true;
      item.source_warning_zh=join(item.source_warning_zh,watch.hold?
        '公告内容可能有变，申请前请向主办方核实。':
        '暂未确认最新报名状态。原公告核对于 '+day(item.last_verified_at||item.checked_at)+'，请先查看官网或联系主办方。');
    }
  }
  return data;
}
export const sections = {
  calls: ['歌剧试镜、剧院招聘与音乐比赛', '#open-calls', 'Opera Auditions'],
  courses: ['大师班与进修', 'masterclasses.html', 'Masterclasses'],
  theatres: ['意大利剧院与招募公告', '#open-calls', 'Teatri'],
  schools: ['意大利音乐学院招生与考学', '#conservatori', 'Conservatori'],
  academies: ['歌剧院培训与青年艺术家计划', '#opera-academies', 'Accademie'],
  music: ['歌剧乐谱、咏叹调与艺术歌曲', '#music-library', 'Opera Scores']
};
const types = {music_competition:'音乐比赛',music_call:'音乐招募',opera_role:'歌剧试镜', choir:'合唱团招募', vocal_competition:'国际声乐比赛',
  concert_performance:'演出', young_artist:'青年艺术家计划', academy:'歌剧学院', theatre_recruitment:'剧院招聘', faculty_recruitment:'院校招聘', conservatory_admission:'音乐学院招生'};
const voices = {soprano:'女高音',mezzo_soprano:'女中音',contralto:'女低音',countertenor:'假声男高音',tenor:'男高音',baritone:'男中音',bass:'男低音',all_voices:'不限声部'};
const join = (...items) => items.filter(Boolean).join(' · ');
const digest = s => createHash('sha256').update(s).digest('hex').slice(0,14);
const slug = id => /^[a-z0-9][a-z0-9-]{0,117}$/.test(String(id)) ? id : digest(String(id));
const dateLabel = d => d?.includes('T') ? day(d)+' '+new Intl.DateTimeFormat('it-IT',{timeZone:'Europe/Rome',hour:'2-digit',minute:'2-digit'}).format(new Date(d))+'（意大利时间）' : d;
const fee = i => i.fee_label_zh || (i.fee_eur == null ? null : i.fee_eur===0?'免费':'€'+i.fee_eur);

export function event(i, course=false) {
  if (!trusted(i) || ['cancelled','withdrawn'].includes(i.registration_status)) return null;
  i=edition.Opera.application(i,'');
  const group = course?'courses':'calls';
  const category = course?edition.Opera.subjectLabel(i)+'进修':types[i.opportunity_type]||'声乐机会';
  const name = auditionText(i.title_zh || i.title);
  const url = course ? i.source_url : i.announcement_url;
  if (!safeLink(url).startsWith('https://')) return null;
  const deadline = i.deadline_conflict ? null : i.application_deadline_at || i.application_deadline_date;
  const closed = i.registration_status==='closed' || (deadline && (deadline.includes('T')? Date.parse(deadline)<Date.now(): deadline<edition.Opera.localDay(i)));
  const preview = i.registration_status==='preview' || Date.parse(i.application_open_at)>Date.now();
  const field = course ? 'start' : (i.audition_start_at||i.audition_start_date) ? 'audition_start' : 'performance_start';
  const endField=field.replace('start','end');
  const start = i[field+'_at']||i[field+'_date'], end = i[endField+'_at']||i[endField+'_date'];
  const dateOf = raw => course ? edition.Opera.courseDay(i,raw) : day(raw);
  const past = (end||start) && dateOf(end||start)<(course?edition.Opera.localDay(i):day());
  const archived = Boolean(past || (!course && closed));
  const dates = start && dateOf(start)+(end && dateOf(end)!==dateOf(start) ? ' 至 '+dateOf(end) : '');
  const deadlineText = i.deadline_conflict?'简章中的截止日期不一致，请向主办方核实':join(dateLabel(deadline),edition.Opera.localCutoff(i,deadline))||null;
  const info = auditionText(i.description_zh || i.eligibility_summary || i.focus_zh || '');
  const title = join(archived?'往期资料':preview?'预告':null, name, course && start && dateOf(start));
  const schema = start && !archived && i.location && (!end || Date.parse(end)>=Date.parse(start)) ? {
    '@type':'Event',name,startDate:start,endDate:end || undefined,
    location:{'@type':'Place',name:i.location}, description:info || name,
    organizer:i.source_name?{'@type':'Organization',name:i.source_name,url:i.source_url}:undefined
  } : null;
  const uncertain=i.confirmation_required||i.deadline_conflict;
  return {group, id:slug(i.id), title, category, archived, schema:uncertain?null:schema, deadline:archived||closed||preview||uncertain?null:deadline,
    summary:join(category,i.location,i.teacher,dates,uncertain?'报名待确认':deadlineText&&'报名截止 '+deadlineText, info),
    facts:[['原文', i.title!==name && i.title],['公告来源',i.source_name],['地点',i.location],['导师',i.teacher],
      ['专业',edition.Opera.subjectLabel(i)],['岗位',i.role],['申请材料',i.materials_zh],['待遇',i.benefits_zh],
      ...edition.Opera.directions(i).map(t=>['申请方向',edition.Opera.directionText(t)]),
      ['声部',(i.voice_types||[]).map(v=>voices[v]).filter(Boolean).join('、')],
      [course?'课程日期':i.opportunity_type==='young_artist'?'培训日期':category.includes('比赛')?'比赛日期':field==='performance_start'?'演出日期':'试镜日期',dates],
      ['时间说明',i.date_label_zh],[uncertain?'原公告截止':'报名截止',deadlineText],['报名状态',closed?'已截止':preview?'预告':uncertain?'待确认':null],
      ['年龄',i.age_label_zh],['费用',fee(i)],['上次核对',day(i.last_verified_at||i.checked_at)]],
    note:join(info,i.source_warning_zh,'报名前请查看主办方最新简章。'),
    links:[['主办方公告',url],['官方简章 PDF',i.official_pdf_url],['报名页面',!uncertain&&!closed&&!preview&&i.application_url!==url&&i.application_url],
      [course?'查看完整课程与申请清单':'按专业查找机会',course?'masterclasses.html?id='+encodeURIComponent(i.id):'#open-calls']]};
}

export function music(i) {
  const s=i.score||{}, file=i.downloadUrl;
  const local = s.format==='pdf' && s.rights_status==='public_domain_verified' && s.rights_basis &&
    s.rights_checked_at && s.territories?.length && i.scorePages>0 && /^data\/scores\/[a-z0-9-]+\.pdf$/.test(file)
    && s.file_url===sourceBase+file && existsSync(file);
  const remote = s.format==='pdf' && s.rights_status==='link_only' &&
    /^https:\/\/(?:archive\.org\/download\/|www\.mutopiaproject\.org\/ftp\/).+\.pdf(?:#page=\d+)?$/.test(safeLink(s.file_url));
  if (!i.composer || !i.title || (i.scoreOnly && !local && (!remote || !i.editionId))) return null;
  const id = i.editionId ? slug(i.editionId) : 'work-'+digest([i.composer,i.title,i.work||''].join('|'));
  const title = join(i.titleZh || (i.scoreType==='opera' && i.aliases?.[0]),i.title);
  const category = i.section || i.kind || '声乐曲目';
  const voice = i.voice!=='待分类' && i.voice;
  return {group:'music',id,title,category,
    summary:join(title,i.composer,i.work,voice,category,s.edition_title,s.source_name,i.summary),
    schema:{'@type':'MusicComposition',name:i.title,alternateName:i.titleZh,composer:{'@type':'Person',name:i.composer}},
    facts:[['作曲',i.composer],['作品',i.work],['声部',voice],['版本',s.edition_title],['页数',i.scorePages],['馆藏与来源',s.source_name],['出版年',s.publication_year]],
    note:join(i.summary,local?'本站提供的版本经公版核查，使用前请核对所在地的版权规定。':remote?'此版本由馆藏机构提供。请遵守来源网站的使用条款。':''),
    links:[['在线读谱',local&&edition.Opera.studyLink(i)],['打开乐谱 PDF',local&&file],['查看馆藏 PDF',remote&&s.file_url],['查看版本来源',s.source_url||i.scoreUrl],
      ['读谱手记 · 偷洒一滴泪',local&&file==='data/scores/una-furtiva-lagrima.pdf'&&'study/lagrima/'],['查唱词与其他版本','#music-library']]};
}

// A work title is not an edition identifier. Keep the original work name in
// MusicComposition, but distinguish namesakes in page titles and catalogue links.
export function distinguishEditions(rows) {
  const musicRows=rows.filter(row=>row.group==='music');
  const counts=new Map();
  for(const row of musicRows)counts.set(row.title,(counts.get(row.title)||0)+1);
  const namesakes=musicRows.filter(row=>counts.get(row.title)>1);
  counts.clear();
  for(const row of namesakes){
    row.title=join(row.title,row.schema.composer.name);
    counts.set(row.title,(counts.get(row.title)||0)+1);
  }
  for(const row of namesakes){
    if(counts.get(row.title)<2)continue;
    const edition='版本 '+row.id;
    row.title=join(row.title,edition);
    row.summary=join(edition,row.summary);
  }
}

export function records() {
  const rows=[];
  for(const name of ['opportunities','masterclasses']) {
    for(const i of listingFeed(name).items) {
      // Retain links for formerly published, verified records. Never advertise archives.
      const archived=i.publication_status==='archived';
      const row=event(archived?{...i,publication_status:'published',registration_status:'closed'}:i,name==='masterclasses');
      if(!row) continue;
      if(archived) {row.archived=true; row.schema=null; row.deadline=null;}
      rows.push(row);
    }
  }
  const translations=feed('conservatori_zh').items;
  const {items,programs=[]}=feed('conservatori_manual');
  const manual=new Map(items.map(r=>[String(r.number),r]));
  for(const i of feed('conservatori').items) {
    const m=manual.get(String(i.number)), zh=translations[i.number];
    const academy=(m?.institution_type||i.institution_type)==='opera_academy' || Number(i.number)>=300 && Number(i.number)<400;
    const url=safeLink(m?.source_url||i.url);
    if(!i.school || !url || i.number==null) continue;
    const group=academy?'academies':'schools';
    const title=join(i.city,i.school);
    const category=academy?'歌剧院培训':'意大利音乐学院考学';
    const requirements=(zh?.r||[]).join(' ');
    rows.push({group,id:slug(i.number),title,category,
      summary:join(title,category,requirements,'查阅院校官网、招生简章及考试要求。'),
      facts:[['城市',i.city],['院校',i.school],['招生资料来源',new URL(url).hostname],['入学要求参考',requirements]],
      note:'历年要求可能调整。请在校方简章中核对学年、专业、语言要求和考试安排。',
      links:[['查看院校公告',url],...programs.filter(p=>p.number===i.number).map(p=>['已开设 · '+p.title,p.source_url]),['查找招生与考试信息',sections[group][1]]]});
  }
  const seen=new Set();
  for(const i of feed('sources')) {
    if(!/^(?:Teatro |Maggio Musicale Fiorentino|Fondazione Teatro |Opera di )/i.test(i.source) || !safeLink(i.url).startsWith('https://')) continue;
    const name=i.source.split(' - ')[0], host=new URL(i.url).hostname.replace(/^www\./,'');
    if(seen.has(host))continue;
    seen.add(host);
    const related=rows.filter(r=>r.group==='calls'&&!r.archived&&new URL(r.links[0][1]).hostname.replace(/^www\./,'')===host);
    rows.push({group:'theatres',id:host.replaceAll('.','-'),title:name,category:'意大利剧院',
      summary:join(name,'歌剧院招募与试镜',host,related.map(r=>r.title).join('、')||'从剧院官网核对试镜、合唱团选拔和申请材料。'),
      facts:[['剧院',name],['官方网站',host]],note:'剧院官网可能同时列出器乐、舞蹈及其他岗位，请核对招募专业、声部和截止日期。',
      links:[['剧院公告',i.url],...related.map(r=>[r.title,'calls/'+r.id+'/']),['浏览歌剧试镜','#open-calls']]});
  }
  // Imported lyrics and candidate schools keep their original in-app visibility, no republication.
  const curated=feed('repertoire').items;
  const local=new Map(curated.filter(i=>i.editionId).map(i=>[i.editionId,i]));
  for (const item of curated) {
    const row=music(item); if(row) rows.push(row);
  }
  for (const item of feed('vocal_scores').items) {
    const same=local.get(item.editionId);
    if (same) {
      if (same.sourceSha256!==item.scoreSha256 || same.title!==item.title ||
          same.score.source_url!==item.score.source_url || same.scorePages!==item.scorePages)
        throw Error('Conflicting library edition: '+item.editionId);
      continue;
    }
    const row=music(item); if(row) rows.push(row);
  }
  distinguishEditions(rows);
  return rows;
}
