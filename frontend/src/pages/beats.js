import {request} from '../api.js';
import {el, display} from '../dom.js';
import {status, titleBlock} from '../widgets.js';

const page = {
  title: '节拍组合签认',
  module: '节拍组合',
  caption: '可踩的节拍组合',
  detail: '复核员先签认可踩的左右脚频和停顿。重签会换新版次，旧练法不能直接沿用到下一步。'
};

function cell(tag, value) { return el(tag, {}, display(value)); }

function table(rows) {
  if (!rows.length) return status('尚无签认组合。');
  return el('div', {class:'scroll'}, el('table', {},
    el('thead', {}, el('tr', {}, ['编号','织架','右脚频次','左脚频次','踏间停顿 s','已签','版次','凭据']
      .map(x => el('th', {scope:'col'}, x)))),
    el('tbody', {}, rows.map(row => el('tr', {},
      cell('td', row.code), cell('td', row.loom), cell('td', row.right_rate),
      cell('td', row.left_rate), cell('td', row.pause), cell('td', row.signed),
      cell('td', row.revision), cell('td', row.note))))));
}

function field(label, name, props = {}) {
  return el('label', {}, el('span', {}, label), el('input', {name, ...props}));
}

function signer(refresh) {
  const notice = status('');
  const role = el('select', {name:'signed'},
    el('option', {value:'true'}, '签认'),
    el('option', {value:'false'}, '撤除'));
  const form = el('form', {class:'action', id:'sign-beat'},
    el('h3', {}, '签认或撤回节拍组合'),
    el('p', {}, '填全左右脚频和停顿才会改写组合；只填编号可延续原值重新签认。'),
    el('div', {class:'fields'},
      field('组合编号', 'code', {required:'', value:'BEAT-01'}),
      field('织架号', 'loom', {required:'', value:'LM-EAST'}),
      field('右脚频次', 'right_rate', {type:'number', step:'any'}),
      field('左脚频次', 'left_rate', {type:'number', step:'any'}),
      field('踏间停顿 s', 'pause', {type:'number', step:'any'}),
      el('label', {}, el('span', {}, '动作'), role),
      field('凭据', 'note', {value:'节拍组合双签'})),
    el('button', {type:'submit'}, '提交签认'), notice);
  form.addEventListener('submit', async event => {
    event.preventDefault();
    const button = form.querySelector('button');
    button.disabled = true;
    notice.className = 'status';
    try {
      const raw = Object.fromEntries(new FormData(form));
      const payload = {code:raw.code, loom:raw.loom, signed:raw.signed === 'true', note:raw.note};
      for (const key of ['right_rate','left_rate','pause']) {
        if (raw[key] !== '') payload[key] = Number(raw[key]);
      }
      const data = await request('/beats/sign-beat', payload);
      notice.textContent = '已写入 ' + data.beat.code + ' 第 ' + data.beat.revision + ' 版'
        + (data.affected_runs.length ? '，影响练法：' + data.affected_runs.join('、') : '');
      notice.classList.add('ok');
      await refresh();
    } catch (error) {
      notice.textContent = error.message;
      notice.classList.add('error');
    } finally { button.disabled = false; }
  });
  return form;
}

export const {title} = page;
export const key = 'beats';

export async function render(root, role) {
  const panel = el('section', {class:'ledger', 'aria-label':page.caption});
  const refresh = async () => {
    try {
      panel.replaceChildren(el('h2', {}, page.caption), table(await request('/beats')));
    } catch (error) { panel.replaceChildren(status(error.message, 'error')); }
  };
  const actions = role === 'reviewer'
    ? el('section', {class:'actions'}, signer(refresh)) : null;
  root.replaceChildren(titleBlock(page.module, page.title, page.detail),
    el('div', {class:'work stack'}, panel, actions));
  await refresh();
}
