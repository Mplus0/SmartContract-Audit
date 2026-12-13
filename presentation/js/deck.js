const data = window.experiment;
const slides = [...document.querySelectorAll('.slides > section')];
const chapterMenu = document.getElementById('chapter-navigation');
const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)').matches;

// Values are embedded in a local file so the slides also work without a data server.
for (const slide of slides) {
  const walker = document.createTreeWalker(slide, NodeFilter.SHOW_TEXT);
  while (walker.nextNode()) {
    const node = walker.currentNode;
    node.data = node.data.replace(/\{\{([\w.]+)\}\}/g, (_, key) => {
      const value = key.split('.').reduce((obj, part) => obj[part], data);
      if (key.endsWith('.time')) return value.toFixed(2);
      return key.endsWith('.tokens') ? value.toLocaleString('en-US') : value;
    });
  }
  if (!slide.dataset.chapter) continue;
  const menu = chapterMenu.content.cloneNode(true);
  const current = menu.querySelector(`a[data-chapter="${slide.dataset.chapter}"]`);
  current.setAttribute('aria-current', 'location');
  slide.prepend(menu);
  slide.dataset.step = '0';
}

const { webBase, auditTask, repairJob } = window.presentationConfig;
const routes = {
  audit: auditTask ? '/audit?task=' + encodeURIComponent(auditTask) : '/audit',
  results: '/experiments?run=Extension%20v2',
  repair: repairJob ? '/repair?job=' + encodeURIComponent(repairJob) : '/repair?case=reentrancy',
  cases: '/manual-repair?case=reentrancy',
};
const demo = document.querySelector('.demo-grid');
function setDemoMode(backup) {
  demo.classList.toggle('backup', backup);
  for (const link of demo.querySelectorAll('a')) {
    const key = link.dataset.demo;
    link.href = backup
      ? (key === 'results' ? 'index.html#/9' : 'assets/web/' + key + '.png')
      : webBase.replace(/\/+$/, '') + '/index.html?project=smartcontract-audit#' + routes[key];
    link.textContent = link.textContent.replace(/（(?:截图|课件)）$/, '') + (backup ? (key === 'results' ? '（课件）' : '（截图）') : '');
  }
}
setDemoMode(false);

const strip = document.querySelector('.sample-strip');
for (const sample of data.samples) {
  const item = document.createElement('i');
  item.classList.toggle('common', sample.common);
  item.title = sample.id + (sample.common ? ' · 四法共同成功' : ' · 部分方法失败');
  strip.append(item);
}
const $ = selector => document.querySelector(selector);
const all = selector => [...document.querySelectorAll(selector)];
const methods = [data.rules, data.slither, data.llm, data.collaborative];

// 版本切换时只滚动两个实际值，环面积和样本总量保持正比。
function prepareSplit() {
  for (const [selector,key] of [['.switch-total','total'],['.split-values h3','version'],
    ['.split-values p:first-of-type strong','dev'],['.split-values p:last-of-type strong','test']]) {
    const node = $(selector);
    node.classList.add('split-number');
    node.innerHTML = [data.v1,data.v3].map((v,i) =>
      `<span>${key === 'version' ? 'Baseline v' + (i ? 3 : 1) : v[key]}</span>`).join('');
  }
}
prepareSplit();
function showSplit(step) {
  const group = step ? data.v3 : data.v1;
  $('.donut svg').style.transform = 'scale(' + Math.sqrt(group.total / data.v3.total) + ')';
  const circles = all('.donut circle');
  ['dev','test'].forEach((key, i) => {
    const rate = group[key] * 100 / group.total;
    circles[i].style.strokeDasharray = (rate - .45) + ' 100';
    circles[i].style.strokeDashoffset = i ? rate - 100 : 0;
    all('.split-values p')[i].lastElementChild.textContent = rate + '%';
  });
  all('.split-number').forEach(node => [...node.children].forEach((child,i) =>
    child.setAttribute('aria-hidden', i !== Math.min(1,step))));
}

const sequences = [
  [['提款人','金库合约','收款合约'], ['申请提款','对外转账','回调金库'],
    ['余额检查通过','余额尚未扣减','再次读到旧余额']],
  [['调用者','钱包合约','所有者记录'], ['再次初始化','未校验权限','写入完成'],
    ['已有所有者','允许重复写入','所有者被改写']],
  [['付款请求方','付款合约','收款方'], ['发起付款','对外转账','返回失败'],
    ['写入已付款标记','等待付款结果','失败后仍记为已付款']],
];
$('.sequence').innerHTML = sequences.map(([roles,messages,states]) => `
  <div class="layer">
    <svg viewBox="0 0 1000 430" role="img" aria-label="${messages.map((m,i)=>m+'，'+states[i]).join('。')}">
      ${roles.map((role,j) => `<g transform="translate(${100+249*j},0)">
        <rect x="-99" width="198" height="65"/><text y="43">${role}</text>
        <path class="lifeline" d="M0 65 V416"/></g>`).join('')}
      <rect class="status-head" x="716" width="284" height="65"/><text class="white" x="858" y="43">程序状态</text>
      ${messages.map((msg,j)=>{
        const y = 151+j*111;
        const x = [100,349,598][j];
        return `<g class="message" style="--i:${j}">
          <text x="${j ? 474 : 225}" y="${y-18}">${msg}</text>
          <g transform="translate(${x},${y}) scale(${j===2?-1:1} 1)">
            <path class="shaft" d="M0 0H231"/><path class="tip" d="M228 -10L249 0L228 10Z"/>
          </g>
          <rect x="716" y="${y-49}" width="284" height="77"/>
          <text x="858" y="${y-1}">${states[j]}</text>
        </g>`;
      }).join('')}
    </svg>
  </div>`).join('');

// 桑基图的所有流带使用相同的每条像素宽度。排除项止于中间节点。
function drawFlow() {
  const { alerts, confirmed, additions, dismissed, final } = data;
  const unit = 210 / final;
  const y = 102 + confirmed * unit;
  const link = (x1,y1,x2,y2,n,color) => {
    const mid = (x1+x2)/2;
    const height = n*unit;
    return `<path fill="${color}" d="M${x1} ${y1} C${mid} ${y1} ${mid} ${y2} ${x2} ${y2}
      v${height} C${mid} ${y2+height} ${mid} ${y1+height} ${x1} ${y1+height}Z"/>`;
  };
  const node = (x,top,n,fill) => `<rect x="${x-6}" y="${top}" width="12" height="${n*unit}" fill="${fill}"/>`;
  const chart = $('.sankey');
  chart.setAttribute('aria-label', `${alerts} 条告警，确认 ${confirmed} 条、排除 ${dismissed} 条，补充 ${additions} 条，最终 ${final} 条发现`);
  chart.innerHTML = `<g class="bands">
    ${link(173,78,475,35,dismissed,'#99969c')}
    ${link(173,78+dismissed*unit,475,102,confirmed,'#ebc4cd')}
    ${link(475,102,825,85,confirmed,'#dba2af')}
    ${link(475,317,825,y-17,additions,'#a7bdc9')}
    ${node(173,78,alerts,'#88001b') + node(475,35,dismissed,'#686772') +
      node(475,102,confirmed,'#88001b') + node(475,317,additions,'#365871') + node(825,85,final,'#88001b')}
    </g>
    <text x="78" y="145">告警</text><text class="total" x="78" y="205">${alerts}</text>
    <text x="569" y="51">排除 ${dismissed}</text><text x="365" y="194">确认 ${confirmed}</text>
    <text x="365" y="351">补充 ${additions}</text><text x="919" y="171">最终发现</text>
    <text class="total" x="919" y="232">${final}</text>`;
}
drawFlow();

function drawRadar() {
  // 四组实际坐标独立绘制，重合时同一轮廓的实线仍可从虚线间隙看到。
  const points = ([p,r,f,s]) => `230,${194-p*1.40} ${230+r*1.4},194 230,${194+f*1.40} ${230-s*1.4},194`;
  const colors = ['#286684','#9b762f','#525262','#a00027'];
  $('.radar').innerHTML = `<svg viewBox="0 0 460 388" role="img" aria-label="精确率、召回率、F1、特异度，四个维度均从 0 到 100%">
    ${[25,50,75,100].map(v=>`<polygon points="${points([v,v,v,v])}"/>`).join('')}
    <path d="M90 194H370 M230 54V334"/>
    <text x="230" y="33">精确率</text><text x="417" y="202">召回率</text>
    <text x="230" y="373">F1</text><text x="43" y="202">特异度</text>
    ${methods.map(({rates:[p,r,f,fp]},i)=>`<polygon class="series" style="stroke:${colors[i]}" points="${points([p,r,f,100-fp])}"/>`).join('')}
  </svg>
  <table class="scores">
    <thead><tr><th>方法</th><th>精确率</th><th>召回率</th><th>F1</th></tr></thead>
    <tbody>${methods.map((m,i)=>`<tr><th><i style="color:${colors[i]}"></i>${i===3?'协同审计':m.name}</th>
      ${m.rates.slice(0,3).map((v,k)=>`<td class="${v===Math.max(...methods.map(method=>method.rates[k]))?'best':''}">${v.toFixed(2)}%</td>`).join('')}</tr>`).join('')}
    </tbody>
  </table>`;
}
drawRadar();

function drawFalseRates() {
  const limit = 8;
  const y = v => 314 - v * 270 / limit;
  $('.false-rate').innerHTML = `<svg viewBox="0 0 1000 388" role="img" aria-label="误报率纵轴 0% 至 8%，数值越低越好">
    ${[0,2,4,6,8].map(v=>`<path d="M78 ${y(v)}H995"/><text x="36" y="${y(v)+8}">${v}%</text>`).join('')}
    ${methods.map((m,i)=>`<g transform="translate(${197+225*i},0)" style="color:${i<2?'#385871':'#88001b'}">
      <line x1="0" y1="314" x2="0" y2="${y(m.rates[3])}"/><circle cy="${y(m.rates[3])}" r="12"/>
      <text class="percent" y="${y(m.rates[3])-25}">${m.rates[3].toFixed(2)}%</text>
      <text class="method" y="350">${m.name}</text><text y="382">误报 ${m.counts[1]} / ${data.negative}</text></g>`).join('')}
  </svg>`;
}
drawFalseRates();

function drawHeat() {
  const max = Math.max(data.positive, data.negative);
  $('.heat').innerHTML = methods.map(({name,counts:[tp,fp,tn,fn]}) => `
    <table><caption>${name}</caption>
    <thead><tr><td></td><th>预测＋</th><th>预测−</th></tr></thead><tbody>
    ${[[tp,fn],[fp,tn]].map((pair,i)=>`<tr><th>${i?'实际−':'实际＋'}</th>${pair.map((v,j) => {
      const intensity = v/max;
      const code = [['TP','FN'],['FP','TN']][i][j];
      return `<td style="background:rgba(136,0,27,${.04+.96*intensity});color:${intensity>.55?'white':'#3b1020'}">
        <span>${code}</span>${v}</td>`;
    }).join('')}</tr>`).join('')}</tbody></table>`).join('');
}
drawHeat();

function showLayer(parent, index) {
  all(parent + ' .layer').forEach((layer, i) => {
    layer.classList.toggle('active', i === index);
    layer.setAttribute('aria-hidden', i !== index);
  });
}
function showMetric(step) {
  showLayer('.chart-space', step);
  $('.cohort b').textContent = ['各轴 0–100% · 特异度 = 1 − 误报率',
    '纵轴 0–8% · 误报率越低越好', `${data.positive} 个阳性，${data.negative} 个阴性`][step];
}

function buildComparison() {
  const comparisons = [
    ['F1','Slither', m=>m.rates[2], '+' + data.f1Gain + ' 个百分点'],
    ['F1','独立 LLM', m=>m.rates[2], '持平'],
    ['累计耗时（秒）','独立 LLM', m=>m.time, '−' + data.timeSaved.toFixed(2) + '%'],
    ['估算费用（美元）','独立 LLM', m=>m.usd, '−' + data.costSaved.toFixed(2) + '%'],
    ['执行成功率','独立 LLM', m=>m.successRate, '持平'],
  ];
  $('.cumulative tbody').innerHTML = comparisons.map(([label,name,read,delta],i)=>{
    const pair = [read(i===0 ? data.slither : data.llm),read(data.collaborative)];
    const rate = i < 2 || i === 4;
    const limit = rate ? 100 : Math.max(...pair);
    return `<tr><th><button type="button" data-stage="${i}" aria-label="${label}对比${name}">${label}</button></th>
      <td>${name}</td>
      ${pair.map(value=>`<td><div class="measure" style="--fill:${100*value/limit}%">${value.toFixed(i===3 ? 5 : 2)}${rate?'%':''}</div></td>`).join('')}
      <td><strong>${delta}</strong></td></tr>`;
  }).join('');
}
buildComparison();
function showComparison(step) {
  all('.cumulative tbody tr').forEach((row,i)=>{
    row.classList.toggle('revealed', i<=step);
    row.classList.toggle('current', i===step);
  });
}

const logic = {
  reentrancy: [['检查余额','转账','扣减余额'],['检查余额','扣减余额','转账']],
  access_control: [['再次初始化','允许写入','所有者被改写'],['再次初始化','拒绝写入','所有者不变']],
  unchecked_external_call: [['付款失败','忽略返回值','仍显示已付款'],['付款失败','回滚付款状态','允许重试']],
};
data.repairs.forEach((r,i) => {
  $('.repair-results tbody').insertAdjacentHTML('beforeend',`<tr><th><button type="button" data-stage="${i}">${r.name}</button></th>
    <td>${r.before} → ${r.after}</td><td>${r.compiled?'通过':'未通过'}</td><td>${r.safe}</td><td>${r.functional}</td></tr>`);
  $('.repair-switch').insertAdjacentHTML('beforeend',`<div class="layer">
    ${logic[r.category].map((sequence,index)=>`<div class="order-line"><b>${index?'修复后':'修复前'}</b>
    ${sequence.map(node=>`<span>${node}</span>`).join('')}</div>`).join('')}</div>`);
});

// 页内按钮和键盘都使用同一个 Reveal 片段索引，讲稿和预览跟随主屏。
const isReceiver = window.parent !== window;
function paint() {
  const slide = Reveal.getCurrentSlide();
  if (!slide) return;
  // 回退到含分组片段的页面时，Reveal 的 f 可能按元素数计数。
  const shown = slide.querySelectorAll('.fragment.visible');
  const step = Math.max(-1, ...Array.from(shown, el => Number(el.dataset.fragmentIndex))) + 1;
  slide.dataset.step = String(step);
  slide.querySelectorAll('[data-stage]').forEach(button => {
    button.setAttribute('aria-pressed', Number(button.dataset.stage) === step);
  });
  if (slide.classList.contains('dataset')) showSplit(step);
  if (slide.classList.contains('risks')) showLayer('.sequence', step);
  if (slide.classList.contains('review')) {
    showLayer('.flow-board',step);
    $('.flow-caption').textContent = step ? data.collaborative.success + ' 次成功审计 · 流带宽度表示条数' : '仅确认项与补充项进入最终结果';
  }
  if (slide.classList.contains('performance')) showMetric(step);
  if (slide.classList.contains('efficiency')) showComparison(step);
  if (slide.classList.contains('validation')) showLayer('.repair-switch',step);
}
all('[data-stage]').forEach(button => button.addEventListener('click', () => {
  if (!isReceiver && !Reveal.isOverview()) Reveal.slide(Reveal.getIndices().h,0,Number(button.dataset.stage)-1);
}));
function setBackup(backup) {
  setDemoMode(backup);
  window.dispatchEvent(new CustomEvent('demo-mode', { detail: backup }));
}
if (isReceiver && window.parent.opener) {
  const sync = event => setDemoMode(event.detail);
  window.parent.opener.addEventListener('demo-mode', sync);
  window.addEventListener('pagehide', () => window.parent.opener?.removeEventListener('demo-mode', sync));
}
showSplit(0);
showMetric(0);
showComparison(0);
showLayer('.flow-board',0);
showLayer('.sequence',0);
showLayer('.repair-switch',0);

document.querySelector('.slides').addEventListener('click', event => {
  if (isReceiver || Reveal.isOverview() || event.target.closest('a,button')) return;
  if (event.target.closest('.present') && !window.getSelection().toString()) Reveal.next();
});
document.addEventListener('keydown', event => {
  if (event.key.toLowerCase() !== 'b' || event.ctrlKey || event.altKey || event.metaKey) return;
  if (Reveal.getCurrentSlide()?.classList.contains('showcase')) {
    event.preventDefault();
    event.stopImmediatePropagation();
    setBackup(!demo.classList.contains('backup'));
  }
}, true);

Reveal.on('ready', () => {
  // Reveal's notes plugin uses the current fragment's notes as a cue sheet.
  for (const slide of slides) {
    const paragraphs = slide.querySelectorAll('aside.notes p');
    for (const element of slide.querySelectorAll('.fragment')) {
      const cue = Number(element.dataset.fragmentIndex) + 2;
      if (paragraphs[cue]) {
        element.setAttribute('data-notes', [paragraphs[0], ...Array.from(paragraphs).slice(cue)]
          .map(p => p.outerHTML).join(''));
      }
    }
  }
  paint();
});
for (const name of ['slidechanged', 'fragmentshown', 'fragmenthidden']) Reveal.on(name, paint);
Reveal.initialize({
  width: 1280, height: 720, margin: 0, minScale: 0.1, maxScale: 4,
  hash: true, center: false, controls: false, progress: false, autoSlide: 0,
  transition: reducedMotion ? 'none' : 'fade', transitionSpeed: 'fast', backgroundTransition: 'none', slideNumber: false,
  autoAnimate: !reducedMotion, autoAnimateUnmatched: false, autoAnimateDuration: .32,
  autoAnimateMatcher: (from, to) => {
    const links = [...from.querySelectorAll('.chapter-nav a')];
    const targets = to.querySelectorAll('.chapter-nav a');
    return links.map((link, i) => ({ from: link, to: targets[i] }))
      .filter(pair => pair.to && pair.from.ariaCurrent !== pair.to.ariaCurrent);
  },
  totalTime: slides.reduce((sum, slide) => sum + Number(slide.dataset.timing), 0),
  plugins: [RevealNotes],
});
