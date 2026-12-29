// Build from the same public projection as the site. No scraper payloads or remote requests.
import { readFileSync, writeFileSync, copyFileSync, mkdirSync } from 'node:fs';
import { pathToFileURL } from 'node:url';
import { join } from 'node:path';
import { base, records, music } from './public-catalog.mjs';
import edition from '../edition.js';

const { safeLink, translated, cityNames, synonyms, day, courseDates } = edition.Opera;
const feed = name => JSON.parse(readFileSync('data/'+name+'.json', 'utf8')).items;
const tabs = {calls:'discover', courses:'discover', music:'scores', schools:'schools', academies:'schools', theatres:'schools'};
const joinText = (...a) => a.filter(Boolean).join(' · ');
const categories = {'意大利剧院':'剧院','国际声乐比赛':'比赛','声乐大师班':'大师班','合唱团招募':'合唱团','歌剧试镜':'试镜','歌剧院培训':'歌剧学院','意大利音乐学院考学':'音乐学院'};

// Rome is UTC+1 or UTC+2 at midnight. Probe in between the two possible
// instants using the site's zone formatter, not the phone's local time zone.
export function expiresAt(date) {
  if (date.includes('T')) return Date.parse(date);
  const next=Date.parse(date+'T00:00:00Z')+86400000;
  return next-(day(next-5400000)===date?3600000:7200000);
}

// Search aliases only. Public records and the URLs still come from public-catalog.
const houses = {
  'teatroallascala.org':['米兰','斯卡拉歌剧院'],
  'carlofelice.it':['热那亚','卡洛·费利切剧院'],
  'teatromassimo.it':['巴勒莫','马西莫剧院 Palermo'],
  'teatroregio.torino.it':['都灵','皇家歌剧院'],
  'operaroma.it':['罗马','罗马歌剧院'],
  'teatroverdi-trieste.com':['的里雅斯特','威尔第剧院'],
  'tcbo.it':['博洛尼亚','市立歌剧院'],
  'maggiofiorentino.com':['佛罗伦萨','五月音乐节 Firenze'],
  'tls-belli.it':['斯波莱托','实验歌剧院'],
  'teatrolafenice.it':['威尼斯','凤凰歌剧院'],
  'liricocagliari.it':['卡利亚里','卡利亚里歌剧院']
};

function sources(row) {
  const links = [];
  for (const [label, raw] of row.links) {
    if (!raw || typeof raw !== 'string') continue;
    const local = label==='打开乐谱 PDF' && /^data\/scores\/[a-z0-9-]+\.pdf$/.test(raw);
    const url = safeLink(local ? base+raw : raw);
    if (!url.startsWith('https://') || links.some(l=>l.url===url)) continue;
    links.push({label: local ? '本站 PDF' : label.replace(/^查看/,''), url, host:new URL(url).hostname});
  }
  return links;
}

export function project(row, aliases=[]) {
  const tab=tabs[row.group];
  if (!tab || row.archived || (tab==='schools' && row.title.includes('旧域名'))) return null;
  const facts=row.facts.filter(([,v])=>v || v===0).map(([label,v])=>({label,value:String(v)}));
  const get=label=>facts.find(f=>f.label===label)?.value || '';
  if (get('报名状态')==='已截止') return null;
  const links=sources(row);
  if (!links.length) return null;
  const category=categories[row.category] || row.category;
  const record={id:row.group+'-'+row.id,tab,category,title:row.title, facts,links, note:row.note||''};
  let extra='';
  if (tab==='discover') {
    const location=get('地点'), cities=translated(location);
    const label=['课程日期','比赛日期','试镜日期','演出日期'].find(get);
    const lastDate=label && get(label);
    const end=lastDate && lastDate.split(' 至 ').pop();
    // A month-only preview expires after that month. Do not invent a registration cutoff.
    const month=get('时间说明').match(/^(\d{4})年(1[0-2]|0?[1-9])月/);
    const previewEnd=month && new Date(Date.UTC(+month[1], +month[2], 0)).toISOString().slice(0,10);
    record.due=row.deadline ? day(row.deadline) : '';
    const limit=row.deadline || end || (get('报名状态')==='预告' && previewEnd);
    if (limit) record.expires=expiresAt(limit);
    record.status=record.due?'截止':get('报名状态')||'核对简章';
    record.title=record.title.replace(/^预告 · /,'').replace(/ · \d{4}-\d{2}-\d{2}$/,'');
    const [start_at,end_at]=(lastDate||'').split(' 至 ');
    const session=courseDates({start_at,end_at,date_label_zh:get('时间说明')});
    record.session=label && session ? label+' '+session : session;
    const city=cities.split(' ')[0];
    const localName=city && cityNames(city).split(' ').find(n=>location.includes(n));
    const place=city && city!=='意大利' ? [city,localName].filter(Boolean).join(' ') : cities || location.split(',')[0];
    const fee=get('费用').split(/[；;（]/)[0].replace(/费€/,'费 €');
    const time=get('报名截止').match(/\d\d:\d\d/);
    record.byline=joinText(place,fee || (record.due && time ? time[0]+' 截止' : ''));
    extra=cities;
  } else if (tab==='scores') {
    record.pdf=links.some(l=>l.label==='本站 PDF')?'本站 PDF':links.some(l=>l.label==='馆藏 PDF')?'馆藏 PDF':'版本来源';
    record.byline=joinText(get('作曲').split(' · ')[0],get('声部'));
    extra=aliases.join(' ');
  } else {
    record.title=get('院校') || row.title;
    const house=houses[links[0].host.replace(/^www[.]/,'')];
    record.city=get('城市') || house?.[0] || translated(record.title);
    record.byline=get('招生资料来源') || get('官方网站');
    extra=joinText(record.city && cityNames(record.city),house?.[1]);
  }
  record.keywords=[record.title,row.category,category,extra,...facts.map(f=>f.value)].join(' ');
  return record;
}

export function snapshot() {
  const aliases=new Map();
  for (const item of [...feed('repertoire'), ...feed('vocal_scores')]) {
    const id=music(item)?.id;
    if (id) aliases.set(id,[...(aliases.get(id)||[]), ...(item.aliases||[])]);
  }
  const items=records().map(r=>project(r,aliases.get(r.id))).filter(Boolean);
  if (new Set(items.map(r=>r.id)).size!==items.length) throw Error('Duplicate public ID');
  for(const item of items) {
    if(!/^[a-z0-9-]+$/.test(item.id)||!item.title||!item.links.length) throw Error('Invalid public item');
    if (item.expires!==undefined && !Number.isFinite(item.expires)) throw Error('Invalid expiry '+item.id);
  }
  return {built:day(),synonyms,items};
}

export function build(out='wechat/miniprogram/generated') {
  const data=snapshot();
  const body='module.exports = '+JSON.stringify(data)+'\n';
  if(Buffer.byteLength(body)>1024*1024) throw Error('Snapshot exceeds the 1 MiB data budget');
  mkdirSync(out,{recursive:true});
  copyFileSync('assets/loggia.svg',join(out,'loggia.svg'));
  for(const name of ['teatro','arena','piano']) copyFileSync('assets/'+name+'.webp',join(out,name+'.webp'));
  writeFileSync(join(out,'catalog.js'),body);
  return data;
}
if (process.argv[1] && import.meta.url===pathToFileURL(process.argv[1]).href) {
  const {built,items}=build();
  console.log('Offline OperaLab edition',built,items.length,'public entries');
}
