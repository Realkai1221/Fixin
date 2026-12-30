import { api, esc, notify, devices } from './common.js';

const statuses = { open: '待处理', draft: '审核中', approved: '已审核', withdrawn: '已撤回' };
const actions = { open: '提交工单', draft: '保存草稿', approve: '审核通过', withdraw: '撤回审核', attach: '补充附件', note: '补充记录' };
const fields = [
  ['title', '案例标题', 240, '用一句话概括现象与结论'],
  ['question', '问题描述', 4000, '记录预期结果和异常现象'],
  ['scope', '适用范围', 8000, '仪器型号、版本、连接方式与实验条件'],
  ['attempts', '已尝试的方法（选填）', 8000, '记录检查步骤和无效尝试'],
  ['solution', '解决方法', 8000, '只填写实际采用的步骤'],
  ['evidence', '复测证据', 8000, '记录复测方法、参考值、实测值与验收依据'],
];

const date = value => new Date(value).toLocaleString('zh-CN', {
  year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit'
});
const reviewing = user => ['admin', 'engineer'].includes(user.role);
const pending = ticket => ['open', 'draft'].includes(ticket.status);
const device = ticket => [devices[ticket.instrument]?.name, ticket.model].filter(Boolean).join(' · ');
const state = ticket => '<span class="badge ticket-' + ticket.status + '">' + statuses[ticket.status] + '</span>';

function fact(label, content) {
  if (!content?.trim()) return '';
  return `<div class="ticket-fact"><dt class="muted small">${esc(label)}</dt><dd>${esc(content)}</dd></div>`;
}

function summary(draft) {
  return `<dl>${fields.map(([key, label]) => fact(label.replace('（选填）', ''), draft[key])).join('')}</dl>`;
}

function inlineError(parent, error) {
  const message = parent.querySelector('[role="alert"]');
  message.hidden = false;
  message.textContent = error.message || '操作失败，请重试。';
}

function showList(panel, user, tickets) {
  const heading = reviewing(user) ? '工程师工作台' : '我的工单';
  const activeCount = tickets.filter(pending).length;
  panel.innerHTML = `<div class="toolbar ticket-spread">
    <h1 class="page-title">${heading}</h1>
    <a href="#help" class="btn">发起排查</a>
  </div>
  ${!tickets.length ? `<div class="card ticket-empty">
    <h2>暂无工单</h2><p class="muted">${reviewing(user) ? '实验用户转交的问题会出现在这里，可查看现场记录并审核解决方案。' : '在仪器排障中转交问题后，可以在这里补充证据并查看处理进度。'}</p>
  </div>` : `<div class="toolbar ticket-filter" role="group" aria-label="工单筛选">
    <button class="btn" data-filter="all" aria-pressed="true">全部 ${tickets.length}</button>
    <button class="btn" data-filter="pending" aria-pressed="false">待处理 ${activeCount}</button>
    <button class="btn" data-filter="done" aria-pressed="false">已处理 ${tickets.length - activeCount}</button>
  </div>
  <div class="card ticket-rows"></div>`}`;
  if (!tickets.length) return;
  const rows = panel.querySelector('.ticket-rows');
  function filter(value) {
    for (const control of panel.querySelectorAll('[data-filter]')) {
      control.setAttribute('aria-pressed', String(value === control.dataset.filter));
    }
    const selected = tickets.filter(t => value === 'all' || (value === 'pending') === pending(t));
    rows.innerHTML = selected.map(t => `<a class="ticket-row" href="#tickets/${encodeURIComponent(t.id)}">
      <div><h3>${esc(t.question)}</h3><p class="muted small">${esc(device(t))} · ${esc(t.reporter)} · ${date(t.updated_at)}</p></div>
      ${state(t)}
    </a>`).join('') || '<p class="muted">没有符合该条件的工单。</p>';
  }
  panel.querySelector('.ticket-filter').addEventListener('click', event => {
    const button = event.target.closest('[data-filter]');
    if (button) filter(button.dataset.filter);
  });
  filter('all');
}

function editor(ticket) {
  return `<h2>审核案例</h2>
    <p class="muted small">${ticket.share
      ? '提交人同意共享。请先去除个人信息和未公开的研究内容，通过审核的摘要将进入实验室案例库。'
      : '此工单仅供提交人和工程师查看。审核通过后，解决方案仍保留在工单内。'}</p>
    <div id="ticket-extract">
      <div class="toolbar"><button type="button" class="btn" data-extract>从原始记录提取草稿</button></div>
      <div class="ticket-proposal" aria-live="polite"></div>
    </div>
    <form class="stack" id="ticket-review">
      ${fields.map(([key, label, limit, placeholder]) => {
        const value = esc(ticket.draft[key] || '');
        const attrs = `name="${key}" maxlength="${limit}" placeholder="${placeholder}" ${key === 'attempts' ? '' : 'required'}`;
        const input = key === 'title' ? `<input ${attrs} value="${value}">` : `<textarea rows="3" ${attrs}>${value}</textarea>`;
        return `<label class="field">${label}${input}</label>`;
      }).join('')}
      <div class="toolbar ticket-spread">
        <button class="btn" value="draft" formnovalidate>保存草稿</button>
        <button class="btn primary" value="approve">${ticket.share ? '审核通过并入库' : '审核通过并结案'}</button>
      </div>
    </form>`;
}

function outcome(ticket, user) {
  if (pending(ticket)) {
    if (reviewing(user)) return editor(ticket);
    return `<h2>处理进度</h2><p class="muted">${ticket.status === 'open'
      ? '已提交，等待工程师处理。可以在现场记录中补充截图。'
      : '工程师正在核对解决方法和复测证据，审核后可在这里查看结论。'}</p>`;
  }
  if (ticket.status === 'withdrawn') {
    return `<h2>该结论已撤回</h2><dl>${fact('撤回原因', ticket.reason)}</dl>
      ${reviewing(user) ? `<details><summary>查看历史版本</summary>${summary(ticket.draft)}</details>` : ''}`;
  }
  return `<h2>审核结果</h2>
    <p class="small muted">${esc(ticket.reviewer)} 审核 · ${ticket.share ? '已收录到实验室案例库' : '仅限本工单查看'}</p>
    ${summary(ticket.draft)}
    ${reviewing(user) ? `<details>
      <summary>撤回审核结果</summary>
      <form id="ticket-withdraw" class="stack">
        <label class="field">撤回原因<textarea required maxlength="2000" rows="3" name="reason" placeholder="哪些证据或适用条件发生了变化？"></textarea></label>
        <button class="btn danger">确认撤回</button>
      </form>
    </details>` : ''}`;
}

function timeline(ticket) {
  return ticket.history.map(entry => `<li>
    <div>${esc(actions[entry.action] || entry.action)} · ${esc(entry.actor)}</div>
    ${entry.message ? `<p class="ticket-text">${esc(entry.message)}</p>` : ''}
    <time class="small muted" datetime="${esc(entry.at)}">${date(entry.at)}</time>
  </li>`).join('');
}

function original(ticket) {
  return `<h2>现场记录</h2>
    <dl>
      ${fact('仪器', device(ticket))}
      ${fact('实验条件', ticket.context)}
      ${fact('检查过程', ticket.attempts)}
      ${fact('提交人报告的方法', ticket.solution)}
      ${fact('提交人报告的复测结果', ticket.evidence)}
    </dl>
    ${ticket.transcript ? `<details><summary>原始对话</summary><p class="ticket-text">${esc(ticket.transcript)}</p></details>` : ''}
    <div class="ticket-attachments">
      <h3>现场附件</h3>
      <div class="ticket-files" aria-live="polite"></div>
      ${pending(ticket) ? `<form id="ticket-upload" class="stack">
        <label class="field">补充实验截图<input type="file" name="file" accept="image/png,image/jpeg,image/webp" required></label>
        <p class="muted small">最多 6 张 PNG、JPEG 或 WebP，每张最多 5 MiB。请先遮挡敏感信息。</p>
        <button class="btn">上传图片</button>
      </form>` : ''}
      <p role="alert" hidden></p>
    </div>
    <h3>工单讨论与处理历史</h3>
    <ol class="ticket-timeline">${timeline(ticket)}</ol>
    ${pending(ticket) ? `<form class="stack" id="ticket-note">
      <label class="field">补充记录或回复<textarea rows="3" maxlength="4000" required name="message"
        placeholder="可向对方追问，或补充实际操作和复测读数。"></textarea></label>
      <p class="muted small">工单讨论仅提交人和审核人员可见。请先移除个人信息。</p>
      <p role="alert" hidden></p><button class="btn">添加记录</button>
    </form>` : ''}`;
}

function bindNotes(panel, path, ticket) {
  const form = panel.querySelector('#ticket-note');
  if (!form) return;
  form.onsubmit = async event => {
    event.preventDefault();
    const button = form.querySelector('button');
    button.disabled = true;
    form.querySelector('[role="alert"]').hidden = true;
    try {
      const data = await api(path + '/notes', { revision: ticket.revision, message: form.message.value });
      ticket.revision = data.ticket.revision;
      ticket.history = data.ticket.history;
      panel.querySelector('.ticket-timeline').innerHTML = timeline(ticket);
      form.reset();
      notify('已保存补充记录');
    } catch (error) {
      inlineError(form, error);
    } finally {
      button.disabled = false;
    }
  };
}

async function loadAttachments(panel, path) {
  const files = panel.querySelector('.ticket-files');
  try {
    const { attachments } = await api(path + '/attachments');
    files.innerHTML = attachments.map(file =>
      `<a href="${esc(file.url)}" target="_blank" rel="noopener">${esc(file.name)}</a>`
    ).join('') || '<p class="small muted">暂无附件</p>';
  } catch (error) {
    files.textContent = error.message || '附件列表暂时无法读取。';
  }
}

function bindUpload(panel, path, ticket) {
  const section = panel.querySelector('.ticket-attachments');
  const form = section.querySelector('form');
  if (!form) return;
  form.addEventListener('submit', async event => {
    event.preventDefault();
    const data = new FormData(form);
    data.set('revision', ticket.revision);
    const file = data.get('file');
    const button = form.querySelector('button');
    section.querySelector('[role="alert"]').hidden = true;
    button.disabled = true;
    try {
      if (!['image/jpeg', 'image/png', 'image/webp'].includes(file.type) || file.size > 5 * 1024 * 1024) {
        throw new Error('请选择 5 MiB 以内的 PNG、JPEG 或 WebP 图片。');
      }
      const response = await fetch(path + '/attachments', { method: 'POST', body: data });
      if (!response.ok) {
        const body = await response.json().catch(() => ({}));
        throw new Error(typeof body.detail === 'string' ? body.detail : '上传失败，请重试。');
      }
      const result = await response.json();
      ticket.revision = result.ticket.revision;
      ticket.history = result.ticket.history;
      panel.querySelector('.ticket-timeline').innerHTML = timeline(ticket);
      form.reset();
      await loadAttachments(panel, path);
      notify('已添加现场附件');
    } catch (error) {
      inlineError(section, error);
    } finally {
      button.disabled = false;
    }
  });
}

function bindExtraction(review, path, ticket) {
  const button = review.querySelector('[data-extract]');
  if (!button) return;
  const proposal = review.querySelector('.ticket-proposal');
  const editor = review.querySelector('#ticket-review');
  button.addEventListener('click', async () => {
    button.disabled = true;
    proposal.textContent = '正在整理原始记录…';
    try {
      const { llm } = await api('/api/info');
      const external = Boolean(llm?.external && llm.available) && window.confirm(
        '允许将本次工单的原始对话和补充讨论发送给 OpenAI 整理草稿吗？选择取消将只使用本地提取。'
      );
      const result = await api(path + '/extract', { revision: ticket.revision, allow_external: external });
      proposal.innerHTML = `<article class="ticket-preview">
        <h3>提取预览 · 尚未保存</h3>
        <p class="muted small">${esc(result.message || '核实以下内容后再填入审核表。')}</p>
        ${summary(result.draft)}
        <div class="toolbar">
          <button type="button" class="btn" data-fill>填入非空建议</button>
          <button type="button" class="btn" data-dismiss>放弃预览</button>
        </div>
      </article>`;
      proposal.querySelector('[data-dismiss]').onclick = () => proposal.replaceChildren();
      proposal.querySelector('[data-fill]').onclick = () => {
        const updates = fields.filter(([name]) => result.draft[name]?.trim());
        const changes = updates.some(([name]) => {
          const current = editor.elements[name].value.trim();
          return current && current !== result.draft[name].trim();
        });
        if (changes && !window.confirm('提取结果将替换表单里的对应内容，继续吗？')) return;
        for (const [name] of updates) editor.elements[name].value = result.draft[name];
        proposal.textContent = '已填入表单，请核实后保存。';
      };
    } catch (error) {
      proposal.textContent = error.message || '提取失败，可以手动填写。';
    } finally {
      button.disabled = false;
    }
  });
}

function showTicket(panel, user, ticket, path) {
  panel.innerHTML = `<div class="toolbar ticket-spread">
      <a href="#tickets" class="btn">工单列表</a>
      <div class="toolbar">${state(ticket)}<span class="muted small">${ticket.share ? '允许共享审核摘要' : '私有工单'}</span></div>
    </div>
    <div><h1 class="page-title ticket-question">${esc(ticket.question)}</h1>
      <p class="small muted">${esc(ticket.reporter)} 提交 · ${date(ticket.created_at)} · ${esc(ticket.id.slice(0, 8))}</p>
    </div>
    <div class="ticket-grid">
      <section class="card stack">${original(ticket)}</section>
      <section class="card stack ticket-review">${outcome(ticket, user)}<p role="alert" hidden></p></section>
    </div>`;
  loadAttachments(panel, path);
  bindUpload(panel, path, ticket);
  bindNotes(panel, path, ticket);
  const review = panel.querySelector('.ticket-review');
  bindExtraction(review, path, ticket);
  review.addEventListener('submit', async event => {
    event.preventDefault();
    const form = event.target;
    const withdrawal = form.id === 'ticket-withdraw';
    const action = withdrawal ? 'withdraw' : event.submitter?.value || 'draft';
    const data = Object.fromEntries(new FormData(form));
    const decision = { revision: ticket.revision, action };
    if (withdrawal) decision.reason = data.reason;
    else decision.draft = data;
    const controls = review.querySelectorAll('button, input, textarea');
    controls.forEach(control => { control.disabled = true; });
    try {
      const result = await api(path + '/review', decision);
      showTicket(panel, user, result.ticket, path);
      notify({ approve: '审核已通过', draft: '已保存草稿', withdraw: '已撤回审核结果' }[action]);
    } catch (error) {
      controls.forEach(control => { control.disabled = false; });
      inlineError(review, error);
    }
  });
}

export async function renderTickets(root, user, id) {
  const panel = document.createElement('div');
  panel.className = 'fixin-tickets stack';
  panel.textContent = '正在读取工单…';
  root.replaceChildren(panel);
  try {
    if (!id) {
      const { tickets } = await api('/api/tickets');
      showList(panel, user, tickets);
      return;
    }
    const path = '/api/tickets/' + encodeURIComponent(id);
    const { ticket } = await api(path);
    showTicket(panel, user, ticket, path);
  } catch (error) {
    panel.innerHTML = `<p role="alert">${esc(error.message)}</p><a class="btn" href="#tickets">工单列表</a>`;
  }
}
