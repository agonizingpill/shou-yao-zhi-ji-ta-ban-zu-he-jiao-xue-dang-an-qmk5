import {request} from '../api.js';
import {el, display} from '../dom.js';
import {status, titleBlock} from '../widgets.js';

const page = {
  title: '平纹转斜纹练法',
  module: '练法路线',
  caption: '练法路线',
  detail: '同架模型从起始节拍找步数最少的练法，每步只改一边脚频或停顿。沿途组合都须签认，判成缎纹的组合绕开。'
};

function field(label, name, props = {}) {
  return el('label', {}, el('span', {}, label), el('input', {name, ...props}));
}

function action(title, help, label, fields, submit, refresh) {
  const notice = status('');
  const button = el('button', {type:'submit'}, label);
  const form = el('form', {class:'action'}, el('h3', {}, title), el('p', {}, help),
    el('div', {class:'fields'}, fields), button, notice);
  form.addEventListener('submit', async event => {
    event.preventDefault();
    button.disabled = true;
    notice.className = 'status';
    try {
      const payload = Object.fromEntries(new FormData(form));
      notice.textContent = await submit(payload);
      notice.classList.add('ok');
      await refresh();
    } catch (error) {
      notice.textContent = error.message;
      notice.classList.add('error');
    } finally { button.disabled = false; }
  });
  return form;
}

function routeTable(route, completed, state) {
  if (!route || !route.length) return status('尚无路线。');
  return el('div', {class:'scroll'}, el('table', {},
    el('thead', {}, el('tr', {}, ['步','组合','右脚频次','左脚频次','踏间停顿 s','改动','判定','概率','确认']
      .map(x => el('th', {scope:'col'}, x)))),
    el('tbody', {}, route.map((step, index) => el('tr', {
      'aria-current': index === completed && state === '练习中' ? 'step' : undefined
    },
      el('td', {}, String(index)),
      el('td', {}, display(step.code)),
      el('td', {}, display(step.right_rate)),
      el('td', {}, display(step.left_rate)),
      el('td', {}, display(step.pause)),
      el('td', {}, display(step.changed || '起点')),
      el('td', {}, display(step.label)),
      el('td', {}, display(step.confidence)),
      el('td', {}, index < completed ? '已确认'
        : index === completed && state === '练习中' ? '当前' : '—'))))));
}

function runCard(run) {
  const route = run.plan.route || [];
  return el('article', {class:'record'},
    el('h3', {}, run.code + ' · ' + run.state),
    el('dl', {},
      el('dt', {}, '织架'), el('dd', {}, display(run.loom)),
      el('dt', {}, '起始节拍'), el('dd', {}, display(run.start_beat)),
      el('dt', {}, '目标纹样'), el('dd', {}, display(run.target_pattern)),
      el('dt', {}, '已确认'), el('dd', {}, run.completed + ' / ' + route.length),
      el('dt', {}, '说明'), el('dd', {}, display(run.explanation))),
    routeTable(route, run.completed, run.state));
}

export const {title} = page;
export const key = 'practice';

export async function render(root, role) {
  const panel = el('section', {class:'ledger', 'aria-label':page.caption});

  const refresh = async () => {
    try {
      const runs = await request('/practice_runs');
      panel.replaceChildren(el('h2', {}, page.caption),
        runs.length ? el('div', {class:'records'}, runs.map(runCard))
                    : status('尚无练法。先找一条路线。'));
    } catch (error) { panel.replaceChildren(status(error.message, 'error')); }
  };

  const finder = action('找练法路线',
    '从起始节拍找步数最少的练法；沿途组合须已签认，判成缎纹的绕开。',
    '找路', [
      field('练法编号', 'code', {required:'', value:'RUN-01'}),
      field('织架号', 'loom', {required:'', value:'LM-EAST'}),
      field('起始节拍', 'start_beat', {required:'', value:'BEAT-01'}),
      field('目标纹样', 'target_pattern', {required:'', value:'斜纹'})],
    async payload => {
      const data = await request('/practice_runs/find-route', payload);
      return data.run.state + ' · ' + data.run.explanation;
    }, refresh);

  const resume = action('续跑找路',
    '按开算时的模型和节拍组合继续找路，不重新拟合。', '续跑',
    [field('练法编号', 'code', {required:'', value:'RUN-01'})],
    async payload => {
      const data = await request('/practice_runs/resume-route', payload);
      return data.run.state + ' · ' + data.run.explanation;
    }, refresh);

  const replan = action('按原模型重找',
    '撤掉后面组合后从当前节拍照原模型重找；待发放时从头重找。', '重找',
    [field('练法编号', 'code', {required:'', value:'RUN-01'})],
    async payload => {
      const data = await request('/practice_runs/replan-route', payload);
      return data.run.state + ' · ' + data.run.explanation;
    }, refresh);

  const release = action('重签并发放',
    '发放与重签一并提交；若重签先办妥，旧练法会被拦下。留空重签栏表示只发放。', '开练',
    [field('练法编号', 'code', {required:'', value:'RUN-01'}),
     field('一并重签组合', 'sign_code', {}),
     field('重签右频', 'sign_right_rate', {type:'number', step:'any'}),
     field('重签左频', 'sign_left_rate', {type:'number', step:'any'}),
     field('重签停顿 s', 'sign_pause', {type:'number', step:'any'})],
    async payload => {
      const body = {code: payload.code};
      if (payload.sign_code) {
        body.sign = {code: payload.sign_code, loom: 'LM-EAST', signed: true, note: '节拍组合双签'};
        for (const [key, out] of [['sign_right_rate','right_rate'],
                                  ['sign_left_rate','left_rate'], ['sign_pause','pause']]) {
          if (payload[key] !== '') body.sign[out] = Number(payload[key]);
        }
      }
      const data = await request('/practice_runs/release-route', body);
      return '已开练 · ' + data.run.code;
    }, refresh);

  const confirm = action('逐步确认练过的节拍',
    '按路线顺序确认当前节拍，不能越过前一步。', '确认当前步',
    [field('练法编号', 'code', {required:'', value:'RUN-01'}),
     field('节拍组合', 'beat', {required:'', value:'BEAT-01'})],
    async payload => {
      const data = await request('/practice_runs/confirm-step', payload);
      return '已确认 ' + payload.beat + '，进度 ' + data.completed + ' / ' + data.route.length;
    }, refresh);

  const actions = role === 'reviewer'
    ? [finder, resume, replan, release, confirm]
    : [finder, resume, replan, confirm];
  root.replaceChildren(titleBlock(page.module, page.title, page.detail),
    el('div', {class:'work'}, panel, el('section', {class:'actions'}, actions)));
  await refresh();
}
