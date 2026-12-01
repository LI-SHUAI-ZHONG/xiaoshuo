import {enc} from './api.js';

export function referenceReviews(queue) {
  return [
    ...queue.methods.map(method=>({text:`核对制作方法《${method.title}》 · 修订 ${method.version}`, url:`kb/items?method=${enc(method.id)}`})),
  ];
}
