if (!window.ITAMCommon) {
  throw new Error('console.common.js is required before console.js');
}

const {
  toastEl,
  statusLabelMap,
  assetTypeLabelMap,
  licenseStatusLabelMap,
  licenseToneLabelMap,
  licenseToneClassMap,
  getAssetStatusTone,
  showToast,
  openConfirmModal,
  openAlertModal,
  api,
  toNullable,
  toNullableNumber,
  formatNumberKR,
  formatDateKR,
  formatDateTimeKR,
  setActiveMenu,
  applyCommonSidebarNav,
  initSidebarToggle,
  escapeHtml,
  formatSessionRemaining,
} = window.ITAMCommon;

const authUiState = {
  me: null,
  remainingSeconds: 0,
  maxSessionSeconds: 0,
  timerId: null,
  lastActivityAt: Date.now(),
  lastTouchAt: 0,
  touchInFlight: false,
  activityBound: false,
};
const USER_ROLE_LABELS = {
  admin: '관리자',
  asset_manager: '자산담당',
  user: '사용자',
};

function getUserRoleLabel(role) {
  return USER_ROLE_LABELS[role] || role || '-';
}

function stopSessionTimer() {
  if (authUiState.timerId) {
    clearInterval(authUiState.timerId);
    authUiState.timerId = null;
  }
}

function startSessionTimer() {
  const el = document.getElementById('authSessionExpiry');
  stopSessionTimer();
  if (!el) return;
  const tick = () => {
    const idleForMs = Date.now() - authUiState.lastActivityAt;
    const isIdle = idleForMs >= 1000;
    if (isIdle) authUiState.remainingSeconds = Math.max(0, authUiState.remainingSeconds - 1);
    el.textContent = `세션 만료: 약 ${formatSessionRemaining(authUiState.remainingSeconds)}`;
    const modalRemain = document.getElementById('myInfoSessionRemain');
    if (modalRemain) modalRemain.textContent = formatSessionRemaining(authUiState.remainingSeconds);
    if (authUiState.remainingSeconds <= 0) {
      stopSessionTimer();
      window.location.href = '/login';
    }
  };
  el.textContent = `세션 만료: 약 ${formatSessionRemaining(authUiState.remainingSeconds)}`;
  authUiState.timerId = setInterval(tick, 1000);
}

async function touchSession() {
  if (authUiState.touchInFlight) return;
  authUiState.touchInFlight = true;
  try {
    const me = await api('/api/v1/auth/touch', { method: 'POST' });
    authUiState.me = me;
    authUiState.remainingSeconds = Math.max(0, Number(me.session_expires_in_seconds || 0));
    authUiState.maxSessionSeconds = Math.max(1, Number(me.session_ttl_seconds || me.session_expires_in_seconds || authUiState.maxSessionSeconds || 1));
    authUiState.lastTouchAt = Date.now();
  } catch (e) {
    // api() handles unauthorized redirect.
  } finally {
    authUiState.touchInFlight = false;
  }
}

function bindActivityTouch() {
  if (authUiState.activityBound) return;
  authUiState.activityBound = true;
  const handler = () => {
    authUiState.lastActivityAt = Date.now();
    if (authUiState.maxSessionSeconds > 0) {
      authUiState.remainingSeconds = authUiState.maxSessionSeconds;
    }
    if (Date.now() - authUiState.lastTouchAt > 15000) {
      touchSession();
    }
  };
  ['click', 'keydown', 'mousedown', 'touchstart', 'scroll', 'mousemove'].forEach((eventName) => {
    window.addEventListener(eventName, handler, { passive: true });
  });
}

function ensureMyInfoModal() {
  let modal = document.getElementById('myInfoModal');
  if (modal) return modal;
  modal = document.createElement('div');
  modal.id = 'myInfoModal';
  modal.className = 'modal hidden';
  modal.innerHTML = `
    <div class="modal-backdrop" data-close-myinfo="1"></div>
    <div class="modal-dialog user-modal">
      <button type="button" class="modal-close-x" id="myInfoCloseXBtn" data-close-myinfo="1" aria-label="닫기">✕</button>
      <h3>내 정보</h3>
      <div class="user-info-grid">
        <div><span>아이디</span><strong id="myInfoUsername">-</strong></div>
        <div><span>표시명</span><strong id="myInfoDisplayName">-</strong></div>
        <div><span>권한</span><strong id="myInfoRole">-</strong></div>
        <div><span>세션 남은시간</span><strong id="myInfoSessionRemain">-</strong></div>
      </div>
      <div class="modal-actions">
        <button type="button" id="openPasswordModalBtn">비밀번호 변경</button>
        <button class="ghost" type="button" id="myInfoCloseBtn">닫기</button>
      </div>
    </div>
  `;
  document.body.appendChild(modal);
  modal.addEventListener('click', (event) => {
    const target = event.target;
    if (target instanceof HTMLElement && target.dataset.closeMyinfo === '1') modal.classList.add('hidden');
  });
  modal.querySelector('#myInfoCloseBtn')?.addEventListener('click', () => modal.classList.add('hidden'));
  modal.querySelector('#myInfoCloseXBtn')?.addEventListener('click', () => modal.classList.add('hidden'));
  modal.querySelector('#openPasswordModalBtn')?.addEventListener('click', () => {
    modal.classList.add('hidden');
    openPasswordModal();
  });
  return modal;
}

function ensurePasswordModal() {
  let modal = document.getElementById('passwordChangeModal');
  if (modal) return modal;
  modal = document.createElement('div');
  modal.id = 'passwordChangeModal';
  modal.className = 'modal hidden';
  modal.innerHTML = `
    <div class="modal-backdrop" data-close-password="1"></div>
    <div class="modal-dialog user-modal">
      <h3>비밀번호 변경</h3>
      <form id="myPasswordForm" class="my-password-form">
        <div class="field-with-label">
          <label class="field-label">현재 비밀번호</label>
          <input type="password" name="current_password" required />
        </div>
        <div class="field-with-label">
          <label class="field-label">새 비밀번호</label>
          <input type="password" name="new_password" minlength="8" required />
        </div>
        <div class="field-with-label">
          <label class="field-label">새 비밀번호 확인</label>
          <input type="password" name="confirm_password" minlength="8" required />
        </div>
      </form>
      <div class="modal-actions">
        <button type="submit" form="myPasswordForm">변경 저장</button>
        <button class="ghost" type="button" id="passwordModalCloseBtn">닫기</button>
      </div>
    </div>
  `;
  document.body.appendChild(modal);
  modal.addEventListener('click', (event) => {
    const target = event.target;
    if (target instanceof HTMLElement && target.dataset.closePassword === '1') modal.classList.add('hidden');
  });
  modal.querySelector('#passwordModalCloseBtn')?.addEventListener('click', () => modal.classList.add('hidden'));
  const pwForm = modal.querySelector('#myPasswordForm');
  pwForm?.addEventListener('submit', async (event) => {
    event.preventDefault();
    const fd = new FormData(pwForm);
    const currentPassword = String(fd.get('current_password') || '');
    const newPassword = String(fd.get('new_password') || '');
    const confirmPassword = String(fd.get('confirm_password') || '');
    if (newPassword.length < 8) return showToast('새 비밀번호는 8자 이상이어야 합니다.', true);
    if (newPassword !== confirmPassword) return showToast('새 비밀번호 확인이 일치하지 않습니다.', true);
    try {
      await api('/api/v1/auth/change-password', {
        method: 'POST',
        body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }),
      });
      pwForm.reset();
      modal.classList.add('hidden');
      showToast('비밀번호가 변경되었습니다');
    } catch (e) {
      showToast(e.message, true);
    }
  });
  return modal;
}

function openPasswordModal() {
  const modal = ensurePasswordModal();
  modal.classList.remove('hidden');
}

function openMyInfoModal() {
  const modal = ensureMyInfoModal();
  if (!authUiState.me) return;
  const roleLabel = getUserRoleLabel(authUiState.me.role);
  const usernameEl = modal.querySelector('#myInfoUsername');
  const displayNameEl = modal.querySelector('#myInfoDisplayName');
  const roleEl = modal.querySelector('#myInfoRole');
  const sessionEl = modal.querySelector('#myInfoSessionRemain');
  if (usernameEl) usernameEl.textContent = authUiState.me.username || '-';
  if (displayNameEl) displayNameEl.textContent = authUiState.me.display_name || '-';
  if (roleEl) roleEl.textContent = roleLabel;
  if (sessionEl) sessionEl.textContent = formatSessionRemaining(authUiState.remainingSeconds);
  modal.classList.remove('hidden');
}

function ensureAdminModal() {
  let modal = document.getElementById('adminUserModal');
  if (modal) return modal;
  modal = document.createElement('div');
  modal.id = 'adminUserModal';
  modal.className = 'modal hidden';
  modal.innerHTML = `
    <div class="modal-backdrop" data-close-admin="1"></div>
    <div class="modal-dialog report-modal admin-modal">
      <button type="button" class="modal-close-x" id="adminUserCloseXBtn" data-close-admin="1" aria-label="닫기">✕</button>
      <h3>사용자 관리</h3>
      <div class="card admin-create-card">
        <form id="adminUserCreateForm" class="grid-form">
          <div class="field-with-label">
            <label class="field-label">아이디</label>
            <input name="username" required />
          </div>
          <div class="field-with-label">
            <label class="field-label">비밀번호</label>
            <input name="password" type="password" minlength="8" required />
          </div>
          <div class="field-with-label">
            <label class="field-label">표시명</label>
            <input name="display_name" />
          </div>
          <div class="field-with-label">
            <label class="field-label">권한</label>
            <select name="role">
              <option value="user">사용자</option>
              <option value="asset_manager">자산담당</option>
              <option value="admin">관리자</option>
            </select>
          </div>
          <button type="submit">사용자 추가</button>
        </form>
      </div>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>ID</th>
              <th>아이디</th>
              <th>표시명</th>
              <th>권한</th>
              <th>상태</th>
              <th>관리</th>
            </tr>
          </thead>
          <tbody id="adminUserTableBody"></tbody>
        </table>
      </div>
      <div class="modal-actions">
        <button class="ghost" type="button" id="adminUserCloseBtn">닫기</button>
      </div>
    </div>
  `;
  document.body.appendChild(modal);
  const closeAdminModal = () => modal.classList.add('hidden');
  modal.addEventListener('click', (event) => {
    const target = event.target;
    if (!(target instanceof HTMLElement)) return;
    if (target.dataset.closeAdmin === '1' || target.closest('[data-close-admin="1"]')) closeAdminModal();
  });
  modal.querySelector('#adminUserCloseBtn')?.addEventListener('click', closeAdminModal);
  modal.querySelector('#adminUserCloseXBtn')?.addEventListener('click', closeAdminModal);
  document.addEventListener('keydown', (event) => {
    if (event.key !== 'Escape') return;
    if (!modal.classList.contains('hidden')) closeAdminModal();
  });
  return modal;
}

const adminPasswordState = {
  userId: null,
  username: '',
};

function ensureAdminPasswordModal() {
  let modal = document.getElementById('adminUserPasswordModal');
  if (modal) return modal;
  modal = document.createElement('div');
  modal.id = 'adminUserPasswordModal';
  modal.className = 'modal hidden';
  modal.innerHTML = `
    <div class="modal-backdrop" data-close-admin-password="1"></div>
    <div class="modal-dialog user-modal">
      <button type="button" class="modal-close-x" id="adminUserPasswordCloseXBtn" data-close-admin-password="1" aria-label="닫기">✕</button>
      <h3>사용자 비밀번호 변경</h3>
      <p class="page-sub" id="adminPasswordTargetUser">대상 사용자: -</p>
      <form id="adminUserPasswordForm" class="my-password-form">
        <div class="field-with-label">
          <label class="field-label">새 비밀번호</label>
          <input type="password" name="new_password" minlength="8" required />
        </div>
        <div class="field-with-label">
          <label class="field-label">새 비밀번호 확인</label>
          <input type="password" name="confirm_password" minlength="8" required />
        </div>
      </form>
      <div class="modal-actions">
        <button type="submit" form="adminUserPasswordForm">변경 저장</button>
        <button class="ghost" type="button" id="adminUserPasswordCloseBtn">닫기</button>
      </div>
    </div>
  `;
  document.body.appendChild(modal);
  const close = () => {
    adminPasswordState.userId = null;
    adminPasswordState.username = '';
    modal.classList.add('hidden');
    modal.querySelector('#adminUserPasswordForm')?.reset();
  };
  modal.addEventListener('click', (event) => {
    const target = event.target;
    if (target instanceof HTMLElement && target.dataset.closeAdminPassword === '1') close();
  });
  modal.querySelector('#adminUserPasswordCloseBtn')?.addEventListener('click', close);
  modal.querySelector('#adminUserPasswordCloseXBtn')?.addEventListener('click', close);
  modal.querySelector('#adminUserPasswordForm')?.addEventListener('submit', async (event) => {
    event.preventDefault();
    if (!adminPasswordState.userId) return;
    const fd = new FormData(event.currentTarget);
    const next = String(fd.get('new_password') || '');
    const confirm = String(fd.get('confirm_password') || '');
    if (next.length < 8) return showToast('비밀번호는 8자 이상이어야 합니다.', true);
    if (next !== confirm) return showToast('비밀번호 확인이 일치하지 않습니다.', true);
    try {
      await api(`/api/v1/admin/users/${adminPasswordState.userId}`, {
        method: 'PATCH',
        body: JSON.stringify({ password: next }),
      });
      showToast('비밀번호가 변경되었습니다');
      close();
      await refreshAdminUsers();
    } catch (e) {
      showToast(e.message, true);
    }
  });
  return modal;
}

function openAdminPasswordModal(userId, username) {
  const modal = ensureAdminPasswordModal();
  adminPasswordState.userId = Number(userId);
  adminPasswordState.username = username || '';
  const targetEl = modal.querySelector('#adminPasswordTargetUser');
  if (targetEl) targetEl.textContent = `대상 사용자: ${username || '-'}`;
  modal.classList.remove('hidden');
}

function renderAdminUsers(users) {
  const body = document.getElementById('adminUserTableBody');
  if (!body) return;
  body.innerHTML = users
    .map((u) => {
      const roleLabel = getUserRoleLabel(u.role);
      const roleOptions = [
        ['user', '사용자'],
        ['asset_manager', '자산담당'],
        ['admin', '관리자'],
      ]
        .map(([value, label]) => `<option value="${value}" ${u.role === value ? 'selected' : ''}>${label}</option>`)
        .join('');
      return `
        <tr>
          <td>${u.id}</td>
          <td>${escapeHtml(u.username)}</td>
          <td>${escapeHtml(u.display_name || '-')}</td>
          <td>${roleLabel}</td>
          <td>${u.is_active ? '활성' : '비활성'}</td>
          <td>
            <div class="ref-actions">
              <button class="ghost" data-user-action="toggle-active" data-id="${u.id}" data-next="${u.is_active ? '0' : '1'}">${u.is_active ? '비활성화' : '활성화'}</button>
              <select class="ghost" data-user-role-select="${u.id}" aria-label="권한 선택">${roleOptions}</select>
              <button class="ghost" data-user-action="set-role" data-id="${u.id}">권한변경</button>
              <button class="ghost" data-user-action="reset-password" data-id="${u.id}" data-username="${escapeHtml(u.username)}">비밀번호변경</button>
              <button class="danger" data-user-action="delete" data-id="${u.id}">삭제</button>
            </div>
          </td>
        </tr>
      `;
    })
    .join('');
}

async function refreshAdminUsers() {
  const users = await api('/api/v1/admin/users');
  renderAdminUsers(users);
}

function bindAdminModalEvents() {
  const modal = ensureAdminModal();
  const form = modal.querySelector('#adminUserCreateForm');
  const tbody = modal.querySelector('#adminUserTableBody');
  form?.addEventListener('submit', async (event) => {
    event.preventDefault();
    try {
      const fd = new FormData(form);
      const payload = {
        username: String(fd.get('username') || '').trim(),
        password: String(fd.get('password') || ''),
        display_name: toNullable(String(fd.get('display_name') || '').trim()),
        role: String(fd.get('role') || 'user'),
        is_active: true,
      };
      await api('/api/v1/admin/users', { method: 'POST', body: JSON.stringify(payload) });
      form.reset();
      showToast('사용자가 추가되었습니다');
      await refreshAdminUsers();
    } catch (e) {
      showToast(e.message, true);
    }
  });
  tbody?.addEventListener('click', async (event) => {
    const target = event.target;
    if (!(target instanceof HTMLButtonElement)) return;
    const userId = target.dataset.id;
    const action = target.dataset.userAction;
    if (!userId || !action) return;
    try {
      if (action === 'toggle-active') {
        await api(`/api/v1/admin/users/${userId}`, {
          method: 'PATCH',
          body: JSON.stringify({ is_active: target.dataset.next === '1' }),
        });
      } else if (action === 'set-role') {
        const roleSelect = tbody.querySelector(`[data-user-role-select="${userId}"]`);
        const nextRole = roleSelect instanceof HTMLSelectElement ? roleSelect.value : '';
        if (!nextRole) {
          showToast('변경할 권한을 선택하세요.', true);
          return;
        }
        await api(`/api/v1/admin/users/${userId}`, {
          method: 'PATCH',
          body: JSON.stringify({ role: nextRole }),
        });
      } else if (action === 'reset-password') {
        openAdminPasswordModal(userId, target.dataset.username || '');
        return;
      } else if (action === 'delete') {
        const confirmed = await openConfirmModal('해당 사용자를 삭제할까요?', '삭제');
        if (!confirmed) return;
        await api(`/api/v1/admin/users/${userId}`, { method: 'DELETE' });
      }
      showToast('저장되었습니다');
      await refreshAdminUsers();
    } catch (e) {
      showToast(e.message, true);
    }
  });
}

async function openAdminModal() {
  const modal = ensureAdminModal();
  if (!modal.dataset.bound) {
    bindAdminModalEvents();
    modal.dataset.bound = '1';
  }
  try {
    await refreshAdminUsers();
    modal.classList.remove('hidden');
  } catch (e) {
    showToast(e.message, true);
  }
}

async function mountAuthSection() {
  const main = document.querySelector('.main');
  if (!main) return;
  const page = document.body.dataset.page;
  if (!page) return;
  try {
    const me = await api('/api/v1/auth/me');
    authUiState.me = me;
    authUiState.remainingSeconds = Math.max(0, Number(me.session_expires_in_seconds || 0));
    authUiState.maxSessionSeconds = Math.max(1, Number(me.session_ttl_seconds || me.session_expires_in_seconds || 1));
    authUiState.lastActivityAt = Date.now();
    authUiState.lastTouchAt = Date.now();
    const section = document.createElement('section');
    section.className = 'auth-strip card';
    const roleLabel = getUserRoleLabel(me.role);
    const adminActionHtml =
      me.role === 'admin'
        ? '<button class="ghost auth-action" type="button" id="openAdminBtn">관리자 기능</button>'
        : '';
    section.innerHTML = `
      <div class="auth-profile">
        <span class="auth-avatar">${String(me.username || 'U').slice(0, 1).toUpperCase()}</span>
        <div>
          <div class="auth-name">${escapeHtml(me.display_name || me.username || '-')}</div>
          <div class="auth-sub">로그인 사용자 정보</div>
        </div>
      </div>
      <div class="auth-meta">
        <span class="auth-badge">권한: ${roleLabel}</span>
        <span class="auth-badge" id="authSessionExpiry"></span>
        <button class="ghost auth-action" type="button" id="openMyInfoBtn">내 정보</button>
        ${adminActionHtml}
        <a class="button-link auth-action" href="/logout">로그아웃</a>
      </div>
    `;
    main.prepend(section);
    bindActivityTouch();
    startSessionTimer();
    section.querySelector('#openMyInfoBtn')?.addEventListener('click', openMyInfoModal);
    section.querySelector('#openAdminBtn')?.addEventListener('click', () => {
      if (authUiState.me?.role !== 'admin') return;
      openAdminModal();
    });
  } catch (e) {
    // api() handles unauthorized redirect to /login.
  }
}

function optionMarkup(items) {
  return items.map((item) => `<option value="${escapeHtml(item.id)}">${escapeHtml(item.name)}</option>`).join('');
}

function optionMarkupByName(items) {
  return items.map((item) => `<option value="${escapeHtml(item.name)}">${escapeHtml(item.name)}</option>`).join('');
}

function normalizeTabName(value) {
  return String(value || '')
    .toLowerCase()
    .replace(/\s+/g, '')
    .replace(/[()]/g, '');
}

async function loadCustomReferenceItemsByTabNameMap(nameMap) {
  const tabs = await api('/api/v1/custom-reference-tabs');
  const tabByNormalized = new Map(tabs.map((tab) => [normalizeTabName(tab.name), tab]));
  const entries = Object.entries(nameMap);
  const resolveTab = (rawNames) => {
    const aliases = (Array.isArray(rawNames) ? rawNames : [rawNames]).map((name) => normalizeTabName(name)).filter(Boolean);
    if (aliases.length === 0) return null;
    for (const alias of aliases) {
      const exact = tabByNormalized.get(alias);
      if (exact) return exact;
    }
    return tabs.find((tab) => {
      const normalizedTab = normalizeTabName(tab.name);
      return aliases.some((alias) => normalizedTab.includes(alias) || alias.includes(normalizedTab));
    }) || null;
  };
  const resolvedTabs = entries
    .map(([key, names]) => [key, resolveTab(names)])
    .filter(([, tab]) => Boolean(tab));
  if (resolvedTabs.length === 0) return {};
  const loaded = await Promise.all(
    resolvedTabs.map(async ([key, tab]) => {
      const items = await api(`/api/v1/custom-reference-tabs/${tab.id}/items`);
      return [key, { tab, items }];
    })
  );
  return Object.fromEntries(loaded);
}

async function loadAllCustomReferenceTabsWithItems() {
  const tabs = await api('/api/v1/custom-reference-tabs');
  if (!tabs.length) return [];
  const rows = await Promise.all(
    tabs.map(async (tab) => {
      const items = await api(`/api/v1/custom-reference-tabs/${tab.id}/items`);
      return { tab, items };
    })
  );
  return rows;
}


async function loadReferenceOptions({ categorySelect, vendorSelect, locationSelect, workGroupSelect, stockTypeSelect, assetTypeSelect, assetStatusSelect, renewalCycleSelect, licenseStatusSelect }) {
  const [categories, vendors, locations, workGroups, stockTypes, assetTypes, assetStatuses, renewalCycles, licenseStatuses] = await Promise.all([
    api('/api/v1/categories'),
    api('/api/v1/vendors'),
    api('/api/v1/locations'),
    api('/api/v1/work-groups'),
    api('/api/v1/stock-types'),
    api('/api/v1/asset-types'),
    api('/api/v1/asset-statuses'),
    api('/api/v1/renewal-cycles'),
    api('/api/v1/license-statuses'),
  ]);

  const fillSelect = (selectEl, defaultLabel, rows, valueKey = 'id', labeler = (row) => row.name) => {
    if (!selectEl) return;
    selectEl.replaceChildren();
    const defaultOption = document.createElement('option');
    defaultOption.value = '';
    defaultOption.textContent = defaultLabel;
    selectEl.append(defaultOption);
    for (const row of rows || []) {
      const option = document.createElement('option');
      option.value = String(row?.[valueKey] ?? '');
      option.textContent = String(labeler(row) ?? '');
      selectEl.append(option);
    }
  };

  fillSelect(categorySelect, '자산분류', categories);
  fillSelect(vendorSelect, '벤더', vendors);
  fillSelect(locationSelect, '위치', locations);
  fillSelect(workGroupSelect, '업무그룹', workGroups);
  fillSelect(stockTypeSelect, '재고 형태', stockTypes);
  fillSelect(assetTypeSelect, '자산유형', assetTypes, 'name', (item) => item.name);
  fillSelect(assetStatusSelect, '자산상태', assetStatuses, 'name', (item) => item.name);
  fillSelect(renewalCycleSelect, '갱신주기', renewalCycles, 'name', (item) => item.name);
  fillSelect(licenseStatusSelect, '라이선스 상태', licenseStatuses, 'name', (item) => item.description || item.name);

  return { categories, vendors, locations, workGroups, stockTypes, assetTypes, assetStatuses, renewalCycles, licenseStatuses };
}

function bindSimpleForm(formId, endpoint, builder, onSuccess) {
  const form = document.getElementById(formId);
  if (!form) return;
  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    try {
      const payload = builder(new FormData(form));
      await api(endpoint, { method: 'POST', body: JSON.stringify(payload) });
      form.reset();
      showToast('저장되었습니다');
      if (onSuccess) await onSuccess();
    } catch (error) {
      showToast(error.message, true);
    }
  });
}

function initDashboard() {
  const kpisEl = document.getElementById('dashboardKpis');
  const statusMixBarEl = document.getElementById('statusMixBar');
  const statusCoverageBadgeEl = document.getElementById('statusCoverageBadge');
  const statusDistListEl = document.getElementById('statusDistList');
  const assetTypeDistListEl = document.getElementById('assetTypeDistList');
  const assetTypeIncludeZeroChk = document.getElementById('assetTypeIncludeZeroChk');
  const topCategoryListEl = document.getElementById('topCategoryList');
  const topLocationListEl = document.getElementById('topLocationList');
  const monthlyTrendListEl = document.getElementById('monthlyTrendList');
  const dueSoonSummaryEl = document.getElementById('dueSoonSummary');
  const operationalInsightListEl = document.getElementById('operationalInsightList');
  const dataQualityListEl = document.getElementById('dataQualityList');
  const riskMetricListEl = document.getElementById('riskMetricList');
  const riskAssetBodyEl = document.getElementById('riskAssetBody');
  const riskWeightBtn = document.getElementById('dashboardRiskWeightBtn');
  const dueSoonBody = document.getElementById('dueSoonBody');
  const recentBody = document.getElementById('recentAssetBody');
  const refreshBtn = document.getElementById('refreshDashboardBtn');
  const dashboardViewSwitchEl = document.getElementById('dashboardViewSwitch');
  const healthScoreRingEl = document.getElementById('healthScoreRing');
  const healthScoreValueEl = document.getElementById('healthScoreValue');
  const healthScoreMetaEl = document.getElementById('healthScoreMeta');
  const healthScoreNoteEl = document.getElementById('healthScoreNote');
  const monthlySparklineEl = document.getElementById('monthlySparkline');
  const monthlyDeltaBadgeEl = document.getElementById('monthlyDeltaBadge');
  const monthlySparklineMetaEl = document.getElementById('monthlySparklineMeta');
  const dueHeatGridEl = document.getElementById('dueHeatGrid');
  const dashboardState = {
    monitor: null,
    view: 'all',
    riskWeights: {
      contract_overdue: 40,
      contract_due_30d: 28,
      eos_overdue: 35,
      eos_due_30d: 22,
      missing_location: 12,
      missing_work_group: 12,
      missing_serial: 10,
      missing_model: 6,
      missing_ownership: 10,
      age_over_5y: 14,
      retired_discount: 8,
    },
  };

  if (!kpisEl) return;
  const dueTypeLabelMap = {
    warranty: '보증',
    contract: '계약',
    license: '라이선스',
  };

  const calcRate = (num, den) => {
    if (!den) return 0;
    return Math.round((num / den) * 100);
  };

  const clamp = (num, min, max) => Math.max(min, Math.min(max, num));

  const applyDashboardView = (view) => {
    dashboardState.view = view;
    const sections = document.querySelectorAll('[data-dashboard-views]');
    sections.forEach((section) => {
      const raw = String(section.getAttribute('data-dashboard-views') || '');
      const views = raw
        .split(',')
        .map((v) => v.trim())
        .filter(Boolean);
      const visible = view === 'all' || views.includes(view) || views.includes('all');
      section.classList.toggle('hidden', !visible);
    });
    const buttons = dashboardViewSwitchEl?.querySelectorAll('button[data-dashboard-view]') || [];
    buttons.forEach((button) => {
      const active = button.dataset.dashboardView === view;
      button.classList.toggle('active', active);
      button.setAttribute('aria-selected', active ? 'true' : 'false');
    });
  };

  const renderKpis = (summary, monitor) => {
    const total = Number(summary.total_assets || 0);
    const assigned = Number(summary.assigned_assets || 0);
    const stock = Number(summary.in_stock_assets || 0);
    const maintenance = Number(summary.maintenance_assets || 0);
    const retired = Number(summary.retired_assets || 0);
    const dueSoon30 = Number(monitor?.risk_metrics?.due_in_30_days || 0);
    const overdue = Number(monitor?.risk_metrics?.overdue_due_items || 0);
    const lastMonth = (monitor.monthly_registrations || []).at(-1)?.count || 0;
    const cards = [
      { label: '전체 자산', value: formatNumberKR(total), meta: '관리 대상', tone: 'neutral' },
      { label: '할당됨', value: formatNumberKR(assigned), meta: `가동률 ${calcRate(assigned, total)}%`, tone: 'assigned' },
      { label: '재고', value: formatNumberKR(stock), meta: `재고율 ${calcRate(stock, total)}%`, tone: 'stock' },
      { label: '유지보수', value: formatNumberKR(maintenance), meta: '운영 관리 필요', tone: 'maintenance' },
      { label: '임박 일정(30일)', value: formatNumberKR(dueSoon30), meta: `지연 ${formatNumberKR(overdue)}건`, tone: dueSoon30 ? 'risk' : 'neutral' },
      { label: '최근 등록(당월)', value: formatNumberKR(lastMonth), meta: `퇴역 ${formatNumberKR(retired)}건`, tone: 'neutral' },
    ];
    kpisEl.innerHTML = cards
      .map(
        (card) => `
          <article class="dashboard-kpi kpi-tone-${card.tone}">
            <div class="kpi-label">${escapeHtml(card.label)}</div>
            <div class="kpi-value">${escapeHtml(card.value)}</div>
            <div class="kpi-meta">${escapeHtml(card.meta)}</div>
          </article>
        `
      )
      .join('');
  };

  const renderStatusMix = (items, totalAssets) => {
    if (!statusMixBarEl) return;
    if (!items?.length || !totalAssets) {
      statusMixBarEl.innerHTML = '<div class="dashboard-empty">데이터 없음</div>';
      if (statusCoverageBadgeEl) statusCoverageBadgeEl.textContent = '커버리지 0%';
      return;
    }
    statusMixBarEl.innerHTML = items
      .map((item) => {
        const pct = Math.max(1, Math.round((item.count / totalAssets) * 100));
        const tone = String(item?.tone || '').trim() || getAssetStatusTone(item?.key || item?.label);
        const toneClass = ['default', 'info', 'success', 'warning', 'danger'].includes(tone) ? tone : 'neutral';
        return `<span class="mix-seg mix-${toneClass}" style="width:${pct}%" title="${escapeHtml(item.label)} ${item.count}건">${pct}%</span>`;
      })
      .join('');
    if (statusCoverageBadgeEl) {
      const covered = items.reduce((acc, item) => acc + Number(item.count || 0), 0);
      statusCoverageBadgeEl.textContent = `커버리지 ${calcRate(covered, totalAssets)}%`;
    }
  };

  const renderMetricList = (el, items, emptyText = '데이터 없음') => {
    if (!el) return;
    if (!items?.length) {
      el.innerHTML = `<li class="page-sub dashboard-empty">${emptyText}</li>`;
      return;
    }
    const max = Math.max(...items.map((item) => item.count), 1);
    const total = items.reduce((acc, item) => acc + Number(item.count || 0), 0);
    el.innerHTML = items
      .map(
        (item) => `
          <li class="metric-item">
            <div class="metric-head">
              <span class="metric-label">${escapeHtml(item.label)}</span>
              <span class="metric-value">${formatNumberKR(item.count)}건 · ${calcRate(item.count, total)}%</span>
            </div>
            <div class="metric-track"><div class="metric-bar" style="width:${Math.max(6, Math.round((item.count / max) * 100))}%"></div></div>
          </li>
        `
      )
      .join('');
  };

  const renderMonthlyTrend = (points) => {
    if (!monthlyTrendListEl) return;
    if (!points?.length) {
      monthlyTrendListEl.innerHTML = '<div class="page-sub dashboard-empty">데이터 없음</div>';
      return;
    }
    const sortedPoints = [...points].sort((a, b) => String(b.month || '').localeCompare(String(a.month || ''), 'ko-KR'));
    const max = Math.max(...sortedPoints.map((p) => p.count), 1);
    monthlyTrendListEl.innerHTML = sortedPoints
      .map(
        (p) => `
          <div class="trend-row dashboard-trend-row">
            <code>${escapeHtml(p.month)}</code>
            <div class="trend-bar-wrap"><div class="trend-bar" style="width:${Math.max(6, Math.round((p.count / max) * 100))}%"></div></div>
            <span class="trend-val">${formatNumberKR(p.count)}</span>
          </div>
        `
      )
      .join('');
  };

  const renderDueSoon = (items, riskMetrics) => {
    const overdue = Number(riskMetrics?.overdue_due_items || 0);
    const urgent = Number(riskMetrics?.due_in_30_days || 0);
    const watch = Number(riskMetrics?.due_after_30_days || 0);
    if (dueSoonSummaryEl) {
      dueSoonSummaryEl.innerHTML = `
        <span class="inline-chip chip-danger">지연 ${formatNumberKR(overdue)}</span>
        <span class="inline-chip chip-warn">30일 이내 ${formatNumberKR(urgent)}</span>
        <span class="inline-chip chip-info">예정 ${formatNumberKR(watch)}</span>
      `;
    }
    if (!dueSoonBody) return;
    if (!items?.length) {
      dueSoonBody.innerHTML = '<tr><td colspan="4" class="page-sub">임박 일정이 없습니다.</td></tr>';
      return;
    }
    dueSoonBody.innerHTML = items
      .map(
        (item) => `
          <tr class="${item.days_left < 0 ? 'row-danger' : item.days_left <= 30 ? 'row-warn' : ''}">
            <td>${escapeHtml(dueTypeLabelMap[item.due_type] || item.due_type)}</td>
            <td>${escapeHtml(item.name)}</td>
            <td>${formatDateKR(item.due_date)}</td>
            <td>${item.days_left >= 0 ? `D-${formatNumberKR(item.days_left)}` : `D+${formatNumberKR(Math.abs(item.days_left))}`}</td>
          </tr>
        `
      )
      .join('');
  };

  const renderModernSummary = (summary, monitor) => {
    const healthSummary = monitor?.health_summary || {};
    const riskMetrics = monitor?.risk_metrics || {};
    const healthScore = clamp(Number(healthSummary.score || 0), 0, 100);
    const healthTone = String(healthSummary.tone || '주의');
    const overdue = Number(riskMetrics.overdue_due_items || 0);
    const due30 = Number(riskMetrics.due_in_30_days || 0);
    const missingCritical = Number(healthSummary.missing_critical || riskMetrics.missing_critical || 0);
    if (healthScoreRingEl) {
      healthScoreRingEl.style.background = `conic-gradient(#1c8df5 ${healthScore}%, #dfe8f3 ${healthScore}% 100%)`;
    }
    if (healthScoreValueEl) healthScoreValueEl.textContent = `${healthScore}`;
    if (healthScoreMetaEl) healthScoreMetaEl.textContent = `${healthTone} · 기준 100`;
    if (healthScoreNoteEl) {
      healthScoreNoteEl.textContent = `핵심누락 ${formatNumberKR(missingCritical)}건 · 지연 ${formatNumberKR(overdue)}건 · 30일 이내 ${formatNumberKR(due30)}건`;
    }

    const points = Array.isArray(monitor?.monthly_registrations) ? [...monitor.monthly_registrations] : [];
    const ordered = points.sort((a, b) => String(a.month || '').localeCompare(String(b.month || ''), 'ko-KR'));
    const max = Math.max(...ordered.map((p) => Number(p.count || 0)), 1);
    if (monthlySparklineEl) {
      monthlySparklineEl.innerHTML = ordered.length
        ? ordered
            .map((p) => {
              const h = clamp(Math.round((Number(p.count || 0) / max) * 100), 8, 100);
              return `<span class="spark-col" style="height:${h}%" title="${escapeHtml(String(p.month || '-'))}: ${formatNumberKR(p.count)}건"></span>`;
            })
            .join('')
        : '<span class="dashboard-empty">데이터 없음</span>';
    }
    const last = Number(ordered.at(-1)?.count || 0);
    const prev = Number(ordered.at(-2)?.count || 0);
    const delta = last - prev;
    if (monthlyDeltaBadgeEl) {
      monthlyDeltaBadgeEl.textContent = `${delta >= 0 ? '+' : ''}${formatNumberKR(delta)}건`;
      monthlyDeltaBadgeEl.classList.toggle('dash-delta-plus', delta >= 0);
      monthlyDeltaBadgeEl.classList.toggle('dash-delta-minus', delta < 0);
    }
    if (monthlySparklineMetaEl) {
      monthlySparklineMetaEl.textContent = ordered.length
        ? `최근 ${ordered.length}개월 · 최대 ${formatNumberKR(max)}건`
        : '월별 등록 데이터가 없습니다.';
    }

    const heatCells = [
      { label: '지연 일정', value: overdue, tone: overdue >= 5 ? 'high' : overdue >= 2 ? 'mid' : 'low' },
      { label: '30일 이내', value: due30, tone: due30 >= 10 ? 'high' : due30 >= 4 ? 'mid' : 'low' },
      { label: '핵심누락', value: missingCritical, tone: missingCritical >= 10 ? 'high' : missingCritical >= 4 ? 'mid' : 'low' },
      { label: '유지보수', value: Number(summary?.maintenance_assets || 0), tone: Number(summary?.maintenance_assets || 0) >= 8 ? 'mid' : 'low' },
      { label: '퇴역/폐기', value: Number(summary?.retired_assets || 0), tone: Number(summary?.retired_assets || 0) >= 8 ? 'mid' : 'low' },
      { label: '재고', value: Number(summary?.in_stock_assets || 0), tone: Number(summary?.in_stock_assets || 0) >= 20 ? 'mid' : 'low' },
    ];
    if (dueHeatGridEl) {
      dueHeatGridEl.innerHTML = heatCells
        .map(
          (cell) => `
            <div class="heat-cell heat-${cell.tone}">
              <span class="heat-label">${escapeHtml(cell.label)}</span>
              <strong class="heat-value">${formatNumberKR(cell.value)}</strong>
            </div>
          `
      )
      .join('');
    }
  };

  const renderComputedInsights = (monitor) => {
    const insights = monitor?.operational_insights || {};
    const quality = monitor?.data_quality || {};
    const makeList = (el, rows) => {
      if (!el) return;
      el.innerHTML = rows
        .map(
          ([k, v]) => `
            <li class="metric-item">
              <div class="metric-head">
                <span class="metric-label">${escapeHtml(k)}</span>
                <span class="metric-value">${escapeHtml(v)}</span>
              </div>
            </li>
          `
        )
        .join('');
    };

    makeList(operationalInsightListEl, [
      ['평균 도입 연차', insights.average_purchase_age_years !== null && insights.average_purchase_age_years !== undefined ? `${insights.average_purchase_age_years}년` : '-'],
      ['계약종료 90일 이내', `${formatNumberKR(insights.contracts_due_90d || 0)}건`],
      ['EOS 90일 이내', `${formatNumberKR(insights.eos_due_90d || 0)}건`],
      ['최근 30일 신규 등록', `${formatNumberKR(insights.recent_assets_30d || 0)}건`],
    ]);
    makeList(dataQualityListEl, [
      ['위치 입력률', `${formatNumberKR(quality.location_rate || 0)}%`],
      ['업무그룹 입력률', `${formatNumberKR(quality.work_group_rate || 0)}%`],
      ['계약종료일 입력률', `${formatNumberKR(quality.contract_end_rate || 0)}%`],
      ['EOS예정일 입력률', `${formatNumberKR(quality.eos_rate || 0)}%`],
      ['시리얼 입력률', `${formatNumberKR(quality.serial_rate || 0)}%`],
      ['자산소유 정보 입력률', `${formatNumberKR(quality.ownership_rate || 0)}%`],
    ]);
  };

  const renderAssetTypeDistribution = (monitor) => {
    const includeZero = Boolean(assetTypeIncludeZeroChk?.checked);
    const items = [...(monitor?.asset_type_distribution || [])]
      .filter((item) => (includeZero ? true : Number(item.count || 0) > 0))
      .sort((a, b) => {
        const diff = Number(b.count || 0) - Number(a.count || 0);
        if (diff !== 0) return diff;
        return String(a.label || '').localeCompare(String(b.label || ''), 'ko-KR');
      });
    renderMetricList(assetTypeDistListEl, items, includeZero ? '자산유형 데이터 없음' : '0건 초과 자산유형이 없습니다');
  };

  const ensureRiskWeightModal = () => {
    let modal = document.getElementById('dashboardRiskWeightModal');
    if (modal) return modal;
    modal = document.createElement('div');
    modal.id = 'dashboardRiskWeightModal';
    modal.className = 'modal hidden';
    modal.innerHTML = `
      <div class="modal-backdrop" data-close-risk-weight="1"></div>
      <div class="modal-dialog user-modal">
        <button type="button" class="modal-close-x" data-close-risk-weight="1" aria-label="닫기">✕</button>
        <h3>리스크 가중치 설정</h3>
        <form id="dashboardRiskWeightForm" class="grid-form">
          <div class="field-with-label"><label class="field-label">계약종료 경과</label><input type="number" min="0" max="100" step="1" name="contract_overdue" /></div>
          <div class="field-with-label"><label class="field-label">계약종료 30일 이내</label><input type="number" min="0" max="100" step="1" name="contract_due_30d" /></div>
          <div class="field-with-label"><label class="field-label">EOS 경과</label><input type="number" min="0" max="100" step="1" name="eos_overdue" /></div>
          <div class="field-with-label"><label class="field-label">EOS 30일 이내</label><input type="number" min="0" max="100" step="1" name="eos_due_30d" /></div>
          <div class="field-with-label"><label class="field-label">위치 미입력</label><input type="number" min="0" max="100" step="1" name="missing_location" /></div>
          <div class="field-with-label"><label class="field-label">업무그룹 미입력</label><input type="number" min="0" max="100" step="1" name="missing_work_group" /></div>
          <div class="field-with-label"><label class="field-label">시리얼 미입력</label><input type="number" min="0" max="100" step="1" name="missing_serial" /></div>
          <div class="field-with-label"><label class="field-label">모델 미입력</label><input type="number" min="0" max="100" step="1" name="missing_model" /></div>
          <div class="field-with-label"><label class="field-label">자산소유 미입력</label><input type="number" min="0" max="100" step="1" name="missing_ownership" /></div>
          <div class="field-with-label"><label class="field-label">도입 5년 이상</label><input type="number" min="0" max="100" step="1" name="age_over_5y" /></div>
          <div class="field-with-label"><label class="field-label">퇴역/폐기 감점</label><input type="number" min="0" max="100" step="1" name="retired_discount" /></div>
        </form>
        <div class="modal-actions">
          <button class="ghost" type="button" id="dashboardRiskWeightCancelBtn">닫기</button>
          <button type="submit" form="dashboardRiskWeightForm">저장</button>
        </div>
      </div>
    `;
    document.body.appendChild(modal);
    const close = () => modal.classList.add('hidden');
    modal.addEventListener('click', (event) => {
      const target = event.target;
      if (target instanceof HTMLElement && target.dataset.closeRiskWeight === '1') close();
    });
    modal.querySelector('#dashboardRiskWeightCancelBtn')?.addEventListener('click', close);
    modal.querySelector('#dashboardRiskWeightForm')?.addEventListener('submit', async (event) => {
      event.preventDefault();
      const form = event.currentTarget;
      const fd = new FormData(form);
      const payload = Object.fromEntries(
        [
          'contract_overdue',
          'contract_due_30d',
          'eos_overdue',
          'eos_due_30d',
          'missing_location',
          'missing_work_group',
          'missing_serial',
          'missing_model',
          'missing_ownership',
          'age_over_5y',
          'retired_discount',
        ].map((key) => [key, Number(fd.get(key) || 0)])
      );
      try {
        const saved = await api('/api/v1/dashboard/risk-weights', { method: 'PATCH', body: JSON.stringify(payload) });
        dashboardState.riskWeights = { ...dashboardState.riskWeights, ...(saved || {}) };
        showToast('리스크 가중치가 저장되었습니다');
        close();
        await refresh();
      } catch (e) {
        showToast(e.message, true);
      }
    });
    return modal;
  };

  const openRiskWeightModal = () => {
    const modal = ensureRiskWeightModal();
    const form = modal.querySelector('#dashboardRiskWeightForm');
    if (!form) return;
    Object.entries(dashboardState.riskWeights || {}).forEach(([key, value]) => {
      if (form.elements[key]) form.elements[key].value = String(value ?? 0);
    });
    modal.classList.remove('hidden');
  };

  const renderRiskMetrics = (monitor) => {
    const riskMetrics = monitor?.risk_metrics || {};
    const riskRows = [
      ['지연 일정 자산/라이선스', `${formatNumberKR(riskMetrics.overdue_due_items || 0)}건`],
      ['30일 이내 만료/종료', `${formatNumberKR(riskMetrics.due_in_30_days || 0)}건`],
      ['31~60일 예정 일정', `${formatNumberKR(riskMetrics.due_after_30_days || 0)}건`],
      ['핵심필드 누락(위치/업무그룹/시리얼)', `${formatNumberKR(riskMetrics.missing_critical || 0)}건`],
      ['노후자산(도입 5년 이상)', `${formatNumberKR(riskMetrics.stale_assets || 0)}건`],
      ['자산소유 정보 미입력', `${formatNumberKR(riskMetrics.missing_ownership || 0)}건`],
      ['위치 편중도(최대)', `${formatNumberKR(riskMetrics.location_concentration_pct || 0)}%`],
      ['리스크 노출도', `${formatNumberKR(riskMetrics.exposure_pct || 0)}%`],
    ];
    if (riskMetricListEl) {
      riskMetricListEl.innerHTML = riskRows
        .map(
          ([k, v]) => `
            <li class="metric-item">
              <div class="metric-head">
                <span class="metric-label">${escapeHtml(k)}</span>
                <span class="metric-value">${escapeHtml(v)}</span>
              </div>
            </li>
          `
        )
        .join('');
    }

    const risky = Array.isArray(monitor?.risky_assets) ? monitor.risky_assets : [];
    if (!riskAssetBodyEl) return;
    if (!risky.length) {
      riskAssetBodyEl.innerHTML = '<tr><td colspan="5" class="page-sub">고위험 자산이 없습니다.</td></tr>';
      return;
    }
    riskAssetBodyEl.innerHTML = risky
      .map(
        (row) => `
          <tr class="${row.score >= 60 ? 'row-danger' : row.score >= 35 ? 'row-warn' : ''}">
            <td><strong>${formatNumberKR(row.score)}</strong></td>
            <td>${escapeHtml(row.name)}</td>
            <td><code>${escapeHtml(row.asset_tag || '-')}</code></td>
            <td>${escapeHtml(row.status)}</td>
            <td>${escapeHtml(row.reason)}</td>
          </tr>
        `
      )
      .join('');
  };

  const renderRecent = (monitor) => {
    const list = Array.isArray(monitor?.recent_assets) ? monitor.recent_assets : [];
    if (!recentBody) return;
    if (!list.length) {
      recentBody.innerHTML = '<tr><td colspan="6" class="page-sub">최근 등록 데이터가 없습니다.</td></tr>';
      return;
    }
    recentBody.innerHTML = list
      .map((a) => {
        const fixedAssetNo = a.fixed_asset_number || '-';
        return `
          <tr>
            <td><code>${escapeHtml(fixedAssetNo)}</code></td>
            <td><code>${escapeHtml(a.asset_tag || '-')}</code></td>
            <td>${escapeHtml(a.name || '-')}</td>
            <td>${escapeHtml(assetTypeLabelMap[a.asset_type] || a.asset_type || '-')}</td>
            <td>${escapeHtml(statusLabelMap[a.status] || a.status || '-')}</td>
            <td>${escapeHtml(formatDateTimeKR(a.created_at))}</td>
          </tr>
        `;
      })
      .join('');
  };

  const refresh = async () => {
    try {
      const [monitor, riskWeights] = await Promise.all([
        api('/api/v1/dashboard/monitor'),
        api('/api/v1/dashboard/risk-weights').catch(() => dashboardState.riskWeights),
      ]);
      dashboardState.monitor = monitor;
      dashboardState.riskWeights = { ...dashboardState.riskWeights, ...(riskWeights || {}) };
      renderKpis(monitor.summary, monitor);
      renderStatusMix(monitor.status_distribution, Number(monitor.summary.total_assets || 0));
      renderMetricList(statusDistListEl, monitor.status_distribution);
      renderAssetTypeDistribution(monitor);
      renderMetricList(topCategoryListEl, monitor.top_categories, '카테고리 데이터 없음');
      renderMetricList(topLocationListEl, monitor.top_locations, '위치 데이터 없음');
      renderMonthlyTrend(monitor.monthly_registrations);
      renderDueSoon(monitor.due_soon, monitor.risk_metrics);
      renderComputedInsights(monitor);
      renderModernSummary(monitor.summary, monitor);
      renderRiskMetrics(monitor);
      renderRecent(monitor);
    } catch (e) {
      showToast(e.message, true);
    }
  };

  assetTypeIncludeZeroChk?.addEventListener('change', () => {
    if (!dashboardState.monitor) return;
    renderAssetTypeDistribution(dashboardState.monitor);
  });
  dashboardViewSwitchEl?.addEventListener('click', (event) => {
    const rawTarget = event.target;
    const button =
      rawTarget instanceof Element
        ? rawTarget.closest('button[data-dashboard-view]')
        : rawTarget instanceof Node
          ? rawTarget.parentElement?.closest('button[data-dashboard-view]')
          : null;
    if (!(button instanceof HTMLButtonElement)) return;
    event.preventDefault();
    const nextView = String(button.dataset.dashboardView || 'all').trim() || 'all';
    applyDashboardView(nextView);
  });
  riskWeightBtn?.addEventListener('click', openRiskWeightModal);

  refreshBtn?.addEventListener('click', refresh);
  applyDashboardView('all');
  refresh();
}

function initLicenseExcelPage() {
  const form = document.getElementById('licenseExcelImportForm');
  const fileInput = document.getElementById('licenseExcelFileInput');
  const dropzone = document.getElementById('licenseExcelDropzone');
  const selectedFileEl = document.getElementById('licenseExcelSelectedFile');
  if (!form || !fileInput || !dropzone) return;

  let selectedFile = null;

  const updateSelectedFileLabel = (file) => {
    if (!selectedFileEl) return;
    selectedFileEl.textContent = file ? `선택된 파일: ${file.name}` : '선택된 파일 없음';
  };

  const acceptFile = (file) => {
    if (!file) return;
    if (!file.name.toLowerCase().endsWith('.xlsx')) {
      showToast('xlsx 파일만 업로드할 수 있습니다.', true);
      return;
    }
    selectedFile = file;
    updateSelectedFileLabel(file);
  };

  const preventDefaults = (event) => {
    event.preventDefault();
    event.stopPropagation();
  };

  ['dragenter', 'dragover', 'dragleave', 'drop'].forEach((eventName) => {
    dropzone.addEventListener(eventName, preventDefaults);
  });

  dropzone.addEventListener('click', () => fileInput.click());
  dropzone.addEventListener('dragenter', () => {
    dropzone.classList.add('dragover');
  });
  dropzone.addEventListener('dragover', () => {
    dropzone.classList.add('dragover');
  });
  dropzone.addEventListener('dragleave', () => dropzone.classList.remove('dragover'));
  dropzone.addEventListener('drop', (event) => {
    dropzone.classList.remove('dragover');
    const file = event.dataTransfer?.files?.[0];
    acceptFile(file);
  });

  fileInput.addEventListener('change', () => {
    const file = fileInput.files?.[0] || null;
    acceptFile(file);
  });

  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    const file = selectedFile || fileInput.files?.[0];
    if (!file) return showToast('업로드할 파일을 선택하세요.', true);
    const fd = new FormData();
    fd.append('file', file);
    try {
      const result = await api('/api/v1/licenses/import-excel', { method: 'POST', body: fd });
      showToast(`완료: ${result.imported_count}건 등록, ${result.skipped_count}건 건너뜀`);
      form.reset();
      selectedFile = null;
      updateSelectedFileLabel(null);
    } catch (e) {
      showToast(e.message, true);
    }
  });
}

function initLicenseCreatePage() {
  const form = document.getElementById('licenseForm');
  const statusSelect = document.getElementById('licenseStatus');
  if (!form) return;

  let licenseStatusCodes = [];
  loadReferenceOptions({ licenseStatusSelect: statusSelect })
    .then((refs) => {
      licenseStatusCodes = refs.licenseStatuses.map((item) => item.name);
      if (statusSelect && !statusSelect.value && licenseStatusCodes.length > 0) {
        statusSelect.value = licenseStatusCodes[0];
      }
    })
    .catch((e) => showToast(e.message, true));

  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    try {
      const fd = new FormData(form);
      const payload = {
        software_name: fd.get('software_name'),
        license_key: fd.get('license_key'),
        seats_total: Number(fd.get('seats_total')),
        seats_used: Number(fd.get('seats_used') || 0),
        vendor_name: toNullable(fd.get('vendor_name')),
        purchase_date: toNullable(fd.get('purchase_date')),
        purchase_cost: toNullableNumber(fd.get('purchase_cost')),
        contract_start_date: toNullable(fd.get('contract_start_date')),
        contract_end_date: toNullable(fd.get('contract_end_date')),
        renewal_date: toNullable(fd.get('renewal_date')),
        notes: toNullable(fd.get('notes')),
        status: fd.get('status') || licenseStatusCodes[0] || '',
      };
      await api('/api/v1/licenses', { method: 'POST', body: JSON.stringify(payload) });
      showToast('라이선스가 등록되었습니다');
      form.reset();
    } catch (e) {
      showToast(e.message, true);
    }
  });
}

function initLicenseListPage() {
  const body = document.getElementById('licenseTableBody');
  const exportBtn = document.getElementById('licenseExportBtn');
  const refreshBtn = document.getElementById('refreshLicensesBtn');
  const searchInput = document.getElementById('licenseSearchInput');
  const statusFilter = document.getElementById('licenseStatusFilter');
  const sortBySelect = document.getElementById('licenseSortBySelect');
  const sortOrderSelect = document.getElementById('licenseSortOrderSelect');
  const memoModal = document.getElementById('licenseMemoModal');
  const memoForm = document.getElementById('licenseMemoForm');
  const memoInput = document.getElementById('licenseMemoInput');
  const memoCancelBtn = document.getElementById('licenseMemoCancelBtn');
  const detailModal = document.getElementById('licenseDetailModal');
  const detailBody = document.getElementById('licenseDetailBody');
  const detailCloseBtn = document.getElementById('licenseDetailCloseBtn');
  const detailPrintBtn = document.getElementById('licenseDetailPrintBtn');
  const editModal = document.getElementById('licenseEditModal');
  const editForm = document.getElementById('licenseEditForm');
  const editCancelBtn = document.getElementById('licenseEditCancelBtn');
  const historyModal = document.getElementById('licenseHistoryModal');
  const historyBody = document.getElementById('licenseHistoryBody');
  const historyCloseBtn = document.getElementById('licenseHistoryCloseBtn');
  if (!body) return;

  const dateSortFields = new Set(['purchase_date', 'contract_end_date', 'renewal_date']);
  const numberSortFields = new Set(['id', 'seats_total', 'seats_used', 'purchase_cost']);
  let cache = [];
  let licenseStatuses = [];
  let licenseStatusToneByCode = {};
  const memoState = { licenseId: null };
  const detailState = { license: null };
  const editState = { licenseId: null };

  const statusBadge = (status) => {
    const code = status || '';
    const label = licenseStatusLabelMap[code] || code || '-';
    const tone = licenseStatusToneByCode[code];
    const klass = licenseToneClassMap[tone] || (code === 'expired' || code === '만료' ? 'status-disposed' : 'status-in-stock');
    return `<span class="status-chip ${klass}">${label}</span>`;
  };

  const setLicenseStatusOptions = () => {
    if (statusFilter) {
      statusFilter.innerHTML =
        '<option value="">전체 상태</option>' +
        licenseStatuses.map((s) => `<option value="${s.name}">${s.description || s.name}</option>`).join('');
    }
    const editStatus = editForm?.elements?.status;
    if (editStatus) {
      editStatus.innerHTML = licenseStatuses.map((s) => `<option value="${s.name}">${s.description || s.name}</option>`).join('');
    }
  };

  const queryString = () => {
    const p = new URLSearchParams();
    if ((searchInput?.value || '').trim()) p.set('q', searchInput.value.trim());
    if (statusFilter?.value) p.set('status', statusFilter.value);
    p.set('sort_by', sortBySelect?.value || 'id');
    p.set('sort_order', sortOrderSelect?.value || 'desc');
    return p.toString();
  };

  const closeMemoModal = () => {
    memoModal?.classList.add('hidden');
    memoState.licenseId = null;
    memoForm?.reset();
  };

  const closeDetailModal = () => {
    detailModal?.classList.add('hidden');
    detailState.license = null;
    if (detailBody) detailBody.innerHTML = '';
  };

  const closeEditModal = () => {
    editModal?.classList.add('hidden');
    editState.licenseId = null;
    editForm?.reset();
  };

  const closeHistoryModal = () => {
    historyModal?.classList.add('hidden');
    if (historyBody) historyBody.innerHTML = '';
  };

  const fillEditForm = (license) => {
    if (!editForm) return;
    editState.licenseId = license.id;
    editForm.elements.software_name.value = license.software_name || '';
    editForm.elements.license_key.value = license.license_key || '';
    editForm.elements.seats_total.value = license.seats_total ?? '';
    editForm.elements.seats_used.value = license.seats_used ?? 0;
    editForm.elements.vendor_name.value = license.vendor_name || '';
    editForm.elements.purchase_date.value = license.purchase_date || '';
    editForm.elements.purchase_cost.value = license.purchase_cost ?? '';
    editForm.elements.contract_start_date.value = license.contract_start_date || '';
    editForm.elements.contract_end_date.value = license.contract_end_date || '';
    editForm.elements.renewal_date.value = license.renewal_date || '';
    editForm.elements.status.value = license.status || licenseStatuses[0]?.name || '';
    editForm.elements.notes.value = license.notes || '';
  };

  const renderDetail = (license) => {
    if (!detailBody) return;
    const statusTone = licenseStatusToneByCode[license.status];
    const statusClass =
      licenseToneClassMap[statusTone] || (license.status === 'expired' || license.status === '만료' ? 'status-disposed' : 'status-in-stock');
    const basicRows = [
      ['ID', license.id],
      ['소프트웨어명', license.software_name],
      ['라이선스 키', license.license_key],
      ['상태', licenseStatusLabelMap[license.status] || license.status],
    ];
    const quantityRows = [
      ['총 라이선스 수량', formatNumberKR(license.seats_total)],
      ['사용 라이선스 수량', formatNumberKR(license.seats_used)],
      ['가용 라이선스 수량', formatNumberKR(Math.max(0, Number(license.seats_total || 0) - Number(license.seats_used || 0)))],
      ['벤더', license.vendor_name || '-'],
    ];
    const lifecycleRows = [
      ['구입일', formatDateKR(license.purchase_date)],
      ['구매금액', formatNumberKR(license.purchase_cost)],
      ['계약시작일', formatDateKR(license.contract_start_date)],
      ['계약종료일', formatDateKR(license.contract_end_date)],
      ['갱신일', formatDateKR(license.renewal_date)],
    ];
    const rowHtml = (rows) =>
      rows.map(([k, v]) => `<div class="detail-item"><div class="detail-label">${k}</div><div class="detail-value">${v}</div></div>`).join('');

    detailBody.innerHTML = `
      <section class="report-head">
        <div class="report-title-row">
          <h4 class="report-title">${license.software_name}</h4>
          <span class="status-chip ${statusClass}">${licenseStatusLabelMap[license.status] || license.status}</span>
        </div>
        <div class="report-meta">
          <article class="meta-card"><div class="meta-label">라이선스 키</div><div class="meta-value">${license.license_key}</div></article>
          <article class="meta-card"><div class="meta-label">벤더</div><div class="meta-value">${license.vendor_name || '-'}</div></article>
          <article class="meta-card"><div class="meta-label">사용/총 수량</div><div class="meta-value">${formatNumberKR(license.seats_used)} / ${formatNumberKR(license.seats_total)}</div></article>
          <article class="meta-card"><div class="meta-label">가용 수량</div><div class="meta-value">${formatNumberKR(Math.max(0, Number(license.seats_total || 0) - Number(license.seats_used || 0)))}</div></article>
        </div>
      </section>
      <div class="report-scroll">
        <div class="report-columns">
          <div class="report-col">
            <section class="report-section">
              <h4>기본 정보</h4>
              <div class="section-body">${rowHtml(basicRows)}</div>
            </section>
            <section class="report-section">
              <h4>수량 정보</h4>
              <div class="section-body">${rowHtml(quantityRows)}</div>
            </section>
          </div>
          <div class="report-col">
            <section class="report-section">
              <h4>생명주기 정보</h4>
              <div class="section-body">${rowHtml(lifecycleRows)}</div>
            </section>
            <section class="report-section">
              <h4>메모</h4>
              <div class="section-body"><div class="detail-value">${license.notes || '-'}</div></div>
            </section>
          </div>
        </div>
      </div>
    `;
  };

  const openDetailModal = async (licenseId) => {
    const license = await api(`/api/v1/licenses/${licenseId}`);
    detailState.license = license;
    renderDetail(license);
    detailModal?.classList.remove('hidden');
  };

  const apply = () => {
    let rows = [...cache];
    const q = (searchInput?.value || '').trim().toLowerCase();
    const status = statusFilter?.value || '';
    const sortBy = sortBySelect?.value || 'id';
    const sortOrder = sortOrderSelect?.value || 'desc';

    if (q) {
      rows = rows.filter((l) => {
        const haystack = [l.software_name, l.license_key, l.vendor_name, l.notes].join(' ').toLowerCase();
        return haystack.includes(q);
      });
    }
    if (status) rows = rows.filter((l) => l.status === status);

    rows.sort((a, b) => {
      let av = a[sortBy];
      let bv = b[sortBy];
      if (numberSortFields.has(sortBy)) {
        av = Number(av || 0);
        bv = Number(bv || 0);
      } else if (dateSortFields.has(sortBy)) {
        av = av ? new Date(av).getTime() : -Infinity;
        bv = bv ? new Date(bv).getTime() : -Infinity;
      } else {
        av = String(av || '').toLowerCase();
        bv = String(bv || '').toLowerCase();
      }
      if (av < bv) return sortOrder === 'asc' ? -1 : 1;
      if (av > bv) return sortOrder === 'asc' ? 1 : -1;
      return 0;
    });

    body.innerHTML = rows
      .map((l) => {
        const available = Math.max(0, Number(l.seats_total || 0) - Number(l.seats_used || 0));
        const encodedNotes = encodeURIComponent(l.notes || '');
        const memoBtn = `<button class="ghost memo-btn icon-action-btn ${l.notes ? 'has-note' : ''}" data-action="memo" data-id="${l.id}" data-notes="${encodedNotes}" title="메모" aria-label="메모">📝</button>`;
        const actionBtns = `
          <div class="ref-actions">
            <button class="ghost icon-action-btn" data-action="edit" data-id="${l.id}" title="수정" aria-label="수정">✏️</button>
            <button class="ghost icon-action-btn" data-action="history" data-id="${l.id}" title="이력" aria-label="이력">🕘</button>
          </div>`;
        return `
          <tr class="asset-row-clickable" data-license-id="${l.id}">
            <td>${l.id}</td>
            <td>${l.software_name}</td>
            <td><code>${l.license_key}</code></td>
            <td>${l.vendor_name || '-'}</td>
            <td>${statusBadge(l.status)}</td>
            <td>${formatNumberKR(l.seats_used)}/${formatNumberKR(l.seats_total)}</td>
            <td>${formatNumberKR(available)}</td>
            <td>${formatDateKR(l.purchase_date)}</td>
            <td>${formatNumberKR(l.purchase_cost)}</td>
            <td>${formatDateKR(l.contract_end_date)}</td>
            <td>${formatDateKR(l.renewal_date)}</td>
            <td>${memoBtn}</td>
            <td>${actionBtns}</td>
          </tr>
        `;
      })
      .join('');
    if (!rows.length) {
      body.innerHTML = '<tr><td colspan="13" class="page-sub">조건에 맞는 라이선스가 없습니다.</td></tr>';
    }
  };

  body.addEventListener('click', async (event) => {
    const target = event.target;
    if (!(target instanceof Element)) return;
    const button = target.closest('button');
    if (button instanceof HTMLButtonElement) {
      const id = button.dataset.id;
      const action = button.dataset.action;
      if (!id || !action) return;
      try {
        if (action === 'memo') {
          memoState.licenseId = Number(id);
          memoInput.value = decodeURIComponent(button.dataset.notes || '');
          memoModal?.classList.remove('hidden');
          memoInput?.focus();
        } else if (action === 'edit') {
          const license = await api(`/api/v1/licenses/${id}`);
          fillEditForm(license);
          editModal?.classList.remove('hidden');
        } else if (action === 'history') {
          const history = await api(`/api/v1/licenses/${id}/history`);
          if (!historyBody) return;
          const eventTypeLabelMap = {
            create: '등록',
            update: '수정',
            memo_update: '메모',
          };
          historyBody.innerHTML = history
            .map((row) => {
              const summaryMeta = [eventTypeLabelMap[row.event_type] || row.event_type || '', row.changed_by || '']
                .filter(Boolean)
                .join(' · ');
              const details = Object.values(row.changes || {})
                .map((change) => `${change.label}: ${change.from ?? '-'} → ${change.to ?? '-'}`)
                .join('<br/>');
              const detailLines = [];
              if (row.comment) detailLines.push(`메모: ${row.comment}`);
              if (details) detailLines.push(details);
              return `<tr>
                <td>${formatDateTimeKR(row.changed_at)}</td>
                <td>${summaryMeta ? `${row.changed_summary || '-'} (${summaryMeta})` : row.changed_summary || '-'}</td>
                <td>${detailLines.join('<br/>') || '-'}</td>
              </tr>`;
            })
            .join('');
          if (!history.length) {
            historyBody.innerHTML = '<tr><td colspan="3" class="page-sub">변경 이력이 없습니다.</td></tr>';
          }
          historyModal?.classList.remove('hidden');
        }
      } catch (e) {
        showToast(e.message, true);
      }
      return;
    }

    const row = target.closest('tr[data-license-id]');
    if (!row) return;
    try {
      await openDetailModal(Number(row.dataset.licenseId));
    } catch (e) {
      showToast(e.message, true);
    }
  });

  memoModal?.addEventListener('click', (event) => {
    const target = event.target;
    if (target instanceof HTMLElement && target.dataset.closeLicenseMemo === '1') closeMemoModal();
  });
  editModal?.addEventListener('click', (event) => {
    const target = event.target;
    if (target instanceof HTMLElement && target.dataset.closeLicenseEdit === '1') closeEditModal();
  });
  historyModal?.addEventListener('click', (event) => {
    const target = event.target;
    if (target instanceof HTMLElement && target.dataset.closeLicenseHistory === '1') closeHistoryModal();
  });
  memoCancelBtn?.addEventListener('click', closeMemoModal);
  editCancelBtn?.addEventListener('click', closeEditModal);
  historyCloseBtn?.addEventListener('click', closeHistoryModal);
  memoForm?.addEventListener('submit', async (event) => {
    event.preventDefault();
    if (!memoState.licenseId) return;
    try {
      await api(`/api/v1/licenses/${memoState.licenseId}/memo`, {
        method: 'PATCH',
        body: JSON.stringify({ notes: toNullable(memoInput.value) }),
      });
      showToast('메모가 저장되었습니다');
      closeMemoModal();
      await refresh();
    } catch (e) {
      showToast(e.message, true);
    }
  });
  editForm?.addEventListener('submit', async (event) => {
    event.preventDefault();
    if (!editState.licenseId) return;
    try {
      const fd = new FormData(editForm);
      const payload = {
        software_name: fd.get('software_name'),
        license_key: fd.get('license_key'),
        seats_total: Number(fd.get('seats_total')),
        seats_used: Number(fd.get('seats_used')),
        vendor_name: toNullable(fd.get('vendor_name')),
        purchase_date: toNullable(fd.get('purchase_date')),
        purchase_cost: toNullableNumber(fd.get('purchase_cost')),
        contract_start_date: toNullable(fd.get('contract_start_date')),
        contract_end_date: toNullable(fd.get('contract_end_date')),
        renewal_date: toNullable(fd.get('renewal_date')),
        notes: toNullable(fd.get('notes')),
        status: fd.get('status'),
      };
      await api(`/api/v1/licenses/${editState.licenseId}`, {
        method: 'PATCH',
        body: JSON.stringify(payload),
      });
      showToast('라이선스 정보가 수정되었습니다');
      closeEditModal();
      await refresh();
    } catch (e) {
      showToast(e.message, true);
    }
  });

  detailModal?.addEventListener('click', (event) => {
    const target = event.target;
    if (target instanceof HTMLElement && target.dataset.closeLicenseDetail === '1') closeDetailModal();
  });
  detailCloseBtn?.addEventListener('click', closeDetailModal);
  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape' && memoModal && !memoModal.classList.contains('hidden')) closeMemoModal();
    if (event.key === 'Escape' && detailModal && !detailModal.classList.contains('hidden')) closeDetailModal();
    if (event.key === 'Escape' && editModal && !editModal.classList.contains('hidden')) closeEditModal();
    if (event.key === 'Escape' && historyModal && !historyModal.classList.contains('hidden')) closeHistoryModal();
  });
  detailPrintBtn?.addEventListener('click', () => {
    if (!detailState.license || !detailBody) return;
    const printWin = window.open('', '_blank', 'width=900,height=700');
    if (!printWin) return;
    printWin.document.write(`
      <!doctype html>
      <html lang="ko">
      <head><meta charset="utf-8"><title>라이선스 상세정보</title>
      <style>
        body{font-family:Arial,sans-serif;padding:20px;color:#1a1f26}
        h1{font-size:20px;margin:0 0 14px}
        .report-head{border:1px solid #d6e2f1;border-radius:10px;padding:12px;background:#f6f9ff;margin-bottom:10px}
        .report-title-row{display:flex;justify-content:space-between;align-items:center;gap:10px}
        .report-title{margin:0;font-size:18px}
        .status-chip{display:inline-flex;border:1px solid #9dbde3;background:#e5f1ff;color:#123f6d;border-radius:999px;padding:3px 10px;font-size:12px;font-weight:700}
        .report-meta{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:8px;margin-top:8px}
        .meta-card{border:1px solid #d7e3f2;border-radius:8px;background:#fff;padding:8px}
        .meta-label{font-size:11px;color:#64758a}
        .meta-value{font-weight:700;margin-top:3px}
        .report-section{border:1px solid #d7e3f2;border-radius:10px;overflow:hidden;margin-bottom:8px}
        .report-section h4{margin:0;padding:8px 10px;background:#f4f8ff;border-bottom:1px solid #dfe8f4;font-size:13px}
        .section-body{padding:10px}
        .report-sections{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}
        .detail-item{display:grid;grid-template-columns:120px 1fr;gap:10px;border-bottom:1px solid #ebeff5;padding:7px 0}
        .detail-label{color:#66798f;font-size:12px}
        .detail-value{font-weight:600}
      </style></head>
      <body><h1>라이선스 상세정보</h1><div>${detailBody.innerHTML}</div></body></html>
    `);
    printWin.document.close();
    printWin.focus();
    printWin.print();
  });

  const refresh = async () => {
    try {
      const prevStatus = statusFilter?.value || '';
      licenseStatuses = await api('/api/v1/license-statuses');
      licenseStatusToneByCode = Object.fromEntries(licenseStatuses.map((s) => [s.name, s.badge_tone || 'info']));
      setLicenseStatusOptions();
      if (statusFilter && prevStatus) statusFilter.value = prevStatus;
      cache = await api(`/api/v1/licenses?${queryString()}`);
      apply();
    } catch (e) {
      showToast(e.message, true);
    }
  };

  [searchInput, statusFilter, sortBySelect, sortOrderSelect].forEach((el) => {
    el?.addEventListener('input', apply);
    el?.addEventListener('change', apply);
  });
  exportBtn?.addEventListener('click', (event) => {
    event.preventDefault();
    window.location.href = `/api/v1/licenses/export-excel?${queryString()}`;
  });
  refreshBtn?.addEventListener('click', refresh);
  refresh();
}
