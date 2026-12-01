import {api,enc} from '../api.js';
import {$,esc,modal,busy,toast} from '../ui.js';

export function showProjectCardSaved(novelId, receipt, {reason='', onStarted=()=>{}}={}) {
  const body=receipt
    ? `<div class="stack"><p>客户端已从小说目录读回并核验项目卡。下一步会读取这份卡作为本书参考。</p>
       <code class="muted" style="overflow-wrap:anywhere">${esc(receipt.path)}</code></div>`
    : `<p class="notice warning">${esc(reason||'项目卡尚未通过落盘核验，请重新保存。')}</p>`;
  const dialog=modal(receipt?'项目卡已保存':'项目卡待保存', body,
    `<button class="secondary" data-close-modal>稍后</button>
     <button class="button" id="confirmProjectCard">${receipt?'继续制作':'重新保存'}</button>`);
  $('#confirmProjectCard').onclick=event=>busy(event.currentTarget,async()=>{
    const path=`/novels/${enc(novelId)}`;
    if(!receipt) {
      const saved=await api.post(path+'/save-project-card');
      showProjectCardSaved(novelId,saved,{onStarted});
      return;
    }
    let result;
    try {
      result=await api.post(path+'/confirm-project-card',{sha256:receipt.sha256});
    } catch (error) {
      if (!error.message.startsWith('PROJECT_CARD_REQUIRED:')) throw error;
      showProjectCardSaved(novelId,null,{reason:error.message,onStarted});
      return;
    }
    dialog.close();
    toast(result.reason||'已启动制作');
    await onStarted();
  });
}
