import {api,enc} from '../api.js';
import {renderCorpus} from './corpus.js';
import {renderCoverageAudit,renderReverseLab,renderExpressionPack,renderCharacterAtlas} from './corpus_lab.js';
import {$,esc,icon,loading,modal,busy,toast,number} from '../ui.js';

const tabs=[
  ['queued','待拆解'],
  ['running','拆解中'],
  ['materials','小说拆解资料'],
  ['coverage','资料覆盖体检'],
  ['expression','灵动用词技巧包'],
  ['atlas','人物图鉴与态度库'],
  ['reverse','反推压测实验室'],
];
const activeJob=status=>['pending','running'].includes(status);
const jobLabels={pending:'正在启动',running:'正在拆解',paused:'已暂停',failed:'拆解失败'};

function openImport(refresh){
  modal('导入参考小说',`<div class="stack"><label class="field"><span>选择 TXT / Markdown 文件，可多选</span><input type="file" id="stagingFiles" accept=".txt,.md,text/plain,text/markdown" multiple></label><label class="field"><span>文本编码</span><select id="stagingEncoding"><option value="utf-8">UTF-8</option><option value="gb18030">GB18030 / GBK</option></select></label><div id="importResult" role="status"></div></div>`, '<button class="secondary" data-close-modal>取消</button><button class="button" id="confirmImport">导入</button>');
  $('#confirmImport').onclick=event=>busy(event.currentTarget,async()=>{
    const files=[...$('#stagingFiles').files];
    if(!files.length)throw new Error('请先选择文件');
    const encoding=$('#stagingEncoding').value,errors=[];
    let count=0;
    for(const file of files){
      try{
        if(file.size>12*1024*1024)throw new Error('文件超过 12 MiB');
        const text=new TextDecoder(encoding,{fatal:true}).decode(await file.arrayBuffer());
        const result=await api.post('/staging',{filename:file.name,text});
        if(!result.duplicate)count++;
      }catch(error){errors.push(`${file.name}：${error.message}`);}
    }
    if(count)await refresh();
    if(errors.length){
      $('#importResult').textContent=`已导入 ${count} 本。${errors.join('；')}`;
      return;
    }
    $('#modalBackdrop').close();
    toast(count===files.length?`已导入 ${count} 本小说`:`已导入 ${count} 本，另有 ${files.length-count} 本已存在`);
  });
}

export async function render(ctx){
  if(ctx.id){
    const book=await api.get(`/staging/${enc(ctx.id)}?include_text=0`,ctx.signal);
    if(!ctx.alive())return;
    const view=ctx.params.get('view');
    const jobs=view==='jobs'||(!view&&!ctx.params.has('version')&&!ctx.params.has('tab')
      &&['queued','decomposing','pending_review'].includes(book.status));
    await renderCorpus(ctx,book,{jobs});
    return;
  }

  const selected=tabs.some(([key])=>key===ctx.params.get('tab'))?ctx.params.get('tab'):'queued';
  ctx.sidebar('预存库',tabs.map(([key,label])=>[`staging?tab=${key}`,label,key==='materials'?'layers':key==='coverage'?'check':key==='reverse'?'search':'inbox']));
  ctx.content.innerHTML=`<div class="page">
    <div class="page-heading"><h1>预存库</h1><button class="button" id="importBooks">${icon('plus')} 导入小说</button></div>
    <nav class="tabs corpus-tabs" id="stagingTabs" aria-label="预存库分类"></nav>
    <section class="card" id="stagingBooks" aria-label="${tabs.find(([key])=>key===selected)[1]}">${loading()}</section>
  </div>`;
  const list=$('#stagingBooks',ctx.content),navigation=$('#stagingTabs',ctx.content);
  let timer;
  ctx.onCleanup(()=>clearTimeout(timer));

  function paintTabs(counts={}){
    navigation.innerHTML=tabs.map(([key,label])=>`<a class="${selected===key?'active':''}" href="#/staging?tab=${key}" ${selected===key?'aria-current="page"':''}>${label}${counts[key]!==undefined?` <span>${counts[key]}</span>`:''}</a>`).join('');
  }

  if(selected==='coverage'||selected==='expression'||selected==='atlas'||selected==='reverse'){
    paintTabs();
    $('#importBooks',ctx.content).onclick=()=>openImport(async()=>{});
    if(selected==='coverage'){
      await renderCoverageAudit(list,ctx);
    }else if(selected==='expression'){
      await renderExpressionPack(list,ctx);
    }else if(selected==='atlas'){
      await renderCharacterAtlas(list,ctx);
    }else{
      await renderReverseLab(list,ctx,{prefillBookId:ctx.params.get('book')||''});
    }
    return;
  }

  function paint(books){
    const included=books.filter(book=>book.status!=='rejected');
    const partitions={
      queued:included.filter(book=>!activeJob(book.job_status)&&book.status!=='decomposing'
        &&(!book.has_decomposition||['paused','failed'].includes(book.job_status))),
      running:included.filter(book=>activeJob(book.job_status)||book.status==='decomposing'),
      materials:included.filter(book=>book.has_decomposition),
    };
    paintTabs({queued:partitions.queued.length,running:partitions.running.length,materials:partitions.materials.length});
    const rows=partitions[selected],scroll=list.querySelector('.staging-book-list')?.scrollTop||0;
    const noBooks={queued:'暂无待拆解小说',running:'暂无正在拆解的小说',materials:'暂无已拆解小说'};
    list.innerHTML=rows.length?`<ul class="staging-book-list" tabindex="0" aria-label="${tabs.find(([key])=>key===selected)[1]}书名列表">${rows.map(book=>{
      const status=jobLabels[book.job_status];
      const progress=book.progress>0&&status==='正在拆解'?` · ${Math.round(book.progress*100)}%`:'';
      const detail=selected==='materials'?`materials${book.material_version?`&amp;version=${book.material_version}`:''}`:'jobs';
      const fromRadar=(book.note||'').includes('扫榜雷达');
      return `<li><a class="todo-row staging-book-link" href="#/staging/${enc(book.id)}?view=${detail}">
        ${icon('book')}<span class="grow"><strong>${esc(book.title)}</strong>${fromRadar?' <span class="tag blue" style="font-size:11px">来自扫榜</span>':''}<small class="muted">${number(book.words)} 字 · ${book.chapters?.length||0} 章${(book.confirmed_types||[]).length?` · 已确认类型 ${book.confirmed_types.length} 项`:''}</small></span>
        ${status&&selected!=='materials'?`<span class="muted">${status}${progress}</span>`:''}${icon('chevron')}
      </a></li>`;
    }).join('')}</ul>`:`<p class="staging-book-empty muted">${noBooks[selected]}</p>`;
    const scrollBox=list.querySelector('.staging-book-list');
    if(scrollBox)scrollBox.scrollTop=scroll;
    return partitions.running.length>0;
  }

  async function refresh(){
    clearTimeout(timer);
    const data=await api.get('/staging',ctx.signal);
    if(!ctx.alive())return;
    if(paint(data.books||[]))timer=setTimeout(poll,2000);
  }
  async function poll(){
    try{await refresh();}
    catch(error){if(ctx.alive()&&error.name!=='AbortError')timer=setTimeout(poll,5000);}
  }
  $('#importBooks',ctx.content).onclick=()=>openImport(refresh);
  await refresh();
}
