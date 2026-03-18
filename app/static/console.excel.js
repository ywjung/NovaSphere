function initExcelPage() {
  const form = document.getElementById('excelImportForm');
  const fileInput = document.getElementById('excelFileInput');
  const dropzone = document.getElementById('excelDropzone');
  const modeSelect = document.getElementById('excelImportMode');
  const sheetSelect = document.getElementById('excelSheetSelect');
  const previewBtn = document.getElementById('excelPreviewBtn');
  const uploadBtn = document.getElementById('excelUploadBtn');
  const selectedFileEl = document.getElementById('excelSelectedFile');
  const previewStateEl = document.getElementById('excelPreviewState');
  const previewMetaEl = document.getElementById('excelPreviewMeta');
  const replaceWarnEl = document.getElementById('excelReplaceWarn');
  const stepStatusEl = document.getElementById('excelStepStatus');
  const importResultEl = document.getElementById('excelImportResult');
  const stepEls = Array.from(document.querySelectorAll('[data-excel-step]'));
  const stepCard2 = document.getElementById('excelStepCard2');
  const stepCard3 = document.getElementById('excelStepCard3');
  const stepCard4 = document.getElementById('excelStepCard4');
  if (!form || !fileInput || !dropzone || !sheetSelect) return;

  let selectedFile = null;
  let previewToken = null;
  let previewSignature = '';
  let uploadCompleted = false;
  let previewFailed = false;
  let busyMode = '';
  const previewBtnDefaultLabel = previewBtn?.textContent || '🔍 사전검증';
  const uploadBtnDefaultLabel = uploadBtn?.textContent || '⤴️ 엑셀 업로드';

  const ensureExcelConfirmModal = () => {
    let modal = document.getElementById('excelUploadConfirmModal');
    if (modal) return modal;
    modal = document.createElement('div');
    modal.id = 'excelUploadConfirmModal';
    modal.className = 'modal hidden';
    modal.setAttribute('role', 'dialog');
    modal.setAttribute('aria-modal', 'true');
    modal.innerHTML = `
      <div class="modal-backdrop" data-close-excel-confirm="1"></div>
      <div class="modal-dialog">
        <h3 id="excelUploadConfirmTitle">확인</h3>
        <p id="excelUploadConfirmMessage" class="page-sub">계속 진행할까요?</p>
        <div class="modal-actions">
          <button type="button" class="ghost" id="excelUploadConfirmCancelBtn">취소</button>
          <button type="button" id="excelUploadConfirmOkBtn">확인</button>
        </div>
      </div>
    `;
    document.body.appendChild(modal);
    return modal;
  };

  const askExcelConfirm = (message, okLabel = '확인') =>
    new Promise((resolve) => {
      const modal = ensureExcelConfirmModal();
      const messageEl = document.getElementById('excelUploadConfirmMessage');
      const cancelBtn = document.getElementById('excelUploadConfirmCancelBtn');
      const okBtn = document.getElementById('excelUploadConfirmOkBtn');
      const backdrop = modal.querySelector('[data-close-excel-confirm="1"]');
      if (!messageEl || !cancelBtn || !okBtn || !(backdrop instanceof HTMLElement)) {
        resolve(false);
        return;
      }
      messageEl.textContent = message;
      okBtn.textContent = okLabel;
      const close = (result) => {
        modal.classList.add('hidden');
        backdrop.removeEventListener('click', onBackdrop);
        cancelBtn.removeEventListener('click', onCancel);
        okBtn.removeEventListener('click', onOk);
        document.removeEventListener('keydown', onKeyDown);
        resolve(result);
      };
      const onBackdrop = () => close(false);
      const onCancel = () => close(false);
      const onOk = () => close(true);
      const onKeyDown = (event) => {
        if (event.key === 'Escape' && !modal.classList.contains('hidden')) close(false);
      };
      backdrop.addEventListener('click', onBackdrop);
      cancelBtn.addEventListener('click', onCancel);
      okBtn.addEventListener('click', onOk);
      document.addEventListener('keydown', onKeyDown);
      modal.classList.remove('hidden');
      okBtn.focus();
    });

  const updateSelectedFileLabel = (file) => {
    if (!selectedFileEl) return;
    selectedFileEl.textContent = file ? `선택된 파일: ${file.name}` : '선택된 파일 없음';
  };
  const updateReplaceWarning = () => {
    if (!replaceWarnEl) return;
    const isReplace = modeSelect?.value === 'replace';
    replaceWarnEl.classList.toggle('hidden', !isReplace);
  };
  const setStepCardLocked = (el, locked) => {
    if (!el) return;
    el.classList.toggle('is-locked', locked);
  };
  const setStepState = (idx, state) => {
    const el = stepEls[idx - 1];
    if (!el) return;
    el.classList.remove('step-active', 'step-done', 'step-error');
    if (state === 'active') el.classList.add('step-active');
    if (state === 'done') el.classList.add('step-done');
    if (state === 'error') el.classList.add('step-error');
    const icon = el.querySelector('.excel-step-state-icon');
    if (!(icon instanceof HTMLElement)) return;
    if (state === 'done') icon.textContent = '✓';
    else if (state === 'active') icon.textContent = '…';
    else if (state === 'error') icon.textContent = '!';
    else icon.textContent = '○';
  };
  const applyBusyState = (mode) => {
    busyMode = mode || '';
    const isBusy = busyMode.length > 0;
    form.setAttribute('aria-busy', isBusy ? 'true' : 'false');
    if (previewBtn) previewBtn.textContent = busyMode === 'preview' ? '검증 중...' : previewBtnDefaultLabel;
    if (uploadBtn) uploadBtn.textContent = busyMode === 'upload' ? '업로드 중...' : uploadBtnDefaultLabel;
    dropzone.classList.toggle('is-busy', isBusy);
    renderStepState();
  };
  const renderStepState = () => {
    const file = selectedFile || fileInput.files?.[0];
    const hasFile = !!file;
    const hasSheet = String(sheetSelect.value || '').trim() !== '';
    const previewReady = !!previewToken;
    const isBusy = busyMode.length > 0;
    const lockStep2 = !hasFile;
    const lockStep3 = !hasFile || !hasSheet;
    const lockStep4 = !previewReady;
    setStepCardLocked(stepCard2, lockStep2);
    setStepCardLocked(stepCard3, lockStep3);
    setStepCardLocked(stepCard4, lockStep4);
    if (modeSelect) modeSelect.disabled = lockStep2 || isBusy;
    if (sheetSelect) sheetSelect.disabled = lockStep2 || isBusy;
    if (previewBtn) previewBtn.disabled = lockStep3 || isBusy;
    if (uploadBtn) uploadBtn.disabled = lockStep4 || isBusy;
    if (fileInput) fileInput.disabled = isBusy;
    let statusText = '1단계 진행 중: 파일을 선택하세요.';
    if (!hasFile) {
      setStepState(1, 'active');
      setStepState(2, 'idle');
      setStepState(3, 'idle');
      setStepState(4, 'idle');
      if (stepStatusEl) stepStatusEl.textContent = statusText;
      return;
    }
    setStepState(1, 'done');
    if (!hasSheet) {
      setStepState(2, 'active');
      setStepState(3, 'idle');
      setStepState(4, 'idle');
      statusText = '2단계 진행 중: 업로드할 시트를 선택하세요.';
      if (stepStatusEl) stepStatusEl.textContent = statusText;
      return;
    }
    setStepState(2, 'done');
    if (!previewReady) {
      setStepState(3, previewFailed ? 'error' : 'active');
      setStepState(4, 'idle');
      statusText = previewFailed
        ? '3단계 확인 필요: 사전검증 오류를 수정한 뒤 다시 검증하세요.'
        : '3단계 진행 중: 사전검증 버튼을 눌러 오류를 확인하세요.';
      if (busyMode === 'preview') statusText = '3단계 진행 중: 사전검증을 수행하고 있습니다.';
      if (stepStatusEl) stepStatusEl.textContent = statusText;
      return;
    }
    setStepState(3, 'done');
    if (!uploadCompleted) {
      setStepState(4, 'active');
      statusText = '4단계 진행 중: 엑셀 업로드 버튼으로 최종 반영하세요.';
      if (busyMode === 'upload') statusText = '4단계 진행 중: 엑셀 업로드를 수행하고 있습니다.';
      if (stepStatusEl) stepStatusEl.textContent = statusText;
      return;
    }
    setStepState(4, 'done');
    if (stepStatusEl) stepStatusEl.textContent = '업로드 완료: 전체 단계가 완료되었습니다.';
  };
  const clearPreviewState = () => {
    previewToken = null;
    previewSignature = '';
    previewFailed = false;
    uploadCompleted = false;
    if (previewStateEl) previewStateEl.textContent = '사전검증이 필요합니다.';
    if (previewMetaEl) previewMetaEl.textContent = '검증 이력 없음';
    renderStepState();
  };
  const resetSheetOptions = () => {
    if (!sheetSelect) return;
    sheetSelect.replaceChildren();
    const option = document.createElement('option');
    option.value = '';
    option.textContent = '업로드 시트 선택';
    sheetSelect.append(option);
  };
  const currentSignature = (file) => {
    const selectedSheet = String(sheetSelect.value || '').trim();
    const replaceExisting = modeSelect?.value === 'replace';
    return file ? `${file.name}:${file.size}:${file.lastModified}:${selectedSheet}:${replaceExisting ? 'replace' : 'append'}` : '';
  };
  const loadSheetOptions = async (file) => {
    if (!file) {
      resetSheetOptions();
      return;
    }
    const fd = new FormData();
    fd.append('file', file);
    const result = await api('/api/v1/assets/import-excel/sheets', { method: 'POST', body: fd });
    const sheets = Array.isArray(result?.sheet_names) ? result.sheet_names : [];
    const defaultSheet = String(result?.default_sheet || '');
    resetSheetOptions();
    for (const name of sheets) {
      const option = document.createElement('option');
      option.value = String(name);
      option.textContent = String(name);
      sheetSelect.append(option);
    }
    if (defaultSheet && sheets.includes(defaultSheet)) sheetSelect.value = defaultSheet;
    else if (sheets.length === 1) sheetSelect.value = sheets[0];
  };
  const renderImportResult = (result, modeLabel, isPreview = false) => {
    if (!importResultEl) return;
    const errors = Array.isArray(result?.errors) ? result.errors : [];
    const warnings = Array.isArray(result?.warnings) ? result.warnings : [];
    const hasErrors = errors.length > 0;
    const title = hasErrors ? (isPreview ? '사전검증 실패' : '업로드 실패') : isPreview ? '사전검증 결과' : '업로드 결과';
    const summary = hasErrors
      ? `오류 ${errors.length}건으로 업로드가 중단되었습니다. 데이터는 저장되지 않았습니다.`
      : isPreview
        ? `${modeLabel} 완료: ${result.imported_count || 0}건 등록 가능`
        : `${modeLabel} 완료: ${result.imported_count || 0}건 등록`;
    importResultEl.replaceChildren();
    const titleEl = document.createElement('h3');
    titleEl.textContent = title;
    const summaryEl = document.createElement('p');
    summaryEl.textContent = summary;
    importResultEl.append(titleEl, summaryEl);
    const warningHeader = document.createElement('p');
    warningHeader.textContent = warnings.length ? `자동 보정 ${warnings.length}건` : '자동 보정 없음';
    importResultEl.append(warningHeader);
    if (warnings.length) {
      const warningList = document.createElement('ul');
      for (const row of warnings) {
        const li = document.createElement('li');
        li.textContent = String(row);
        warningList.append(li);
      }
      importResultEl.append(warningList);
    }
    if (errors.length) {
      const errorHeader = document.createElement('p');
      errorHeader.textContent = '오류 목록';
      const errorList = document.createElement('ul');
      for (const row of errors) {
        const li = document.createElement('li');
        li.textContent = String(row);
        errorList.append(li);
      }
      importResultEl.append(errorHeader, errorList);
    }
    importResultEl.classList.remove('hidden');
  };

  const readSelectedFile = () => selectedFile || fileInput.files?.[0];

  const runImport = async (isPreview) => {
    if (busyMode) return;
    const file = readSelectedFile();
    if (!file) return showToast('업로드할 파일을 선택하세요.', true);
    const selectedSheet = String(sheetSelect.value || '').trim();
    if (!selectedSheet) return showToast('업로드할 시트를 선택하세요.', true);
    const replaceExisting = modeSelect?.value === 'replace';
    if (!isPreview && replaceExisting) {
      const confirmed = await askExcelConfirm('기존 자산 데이터를 모두 삭제하고 업로드합니다. 계속할까요?', '삭제 후 업로드');
      if (!confirmed) return;
    }
    if (!isPreview) {
      const signature = currentSignature(file);
      if (!previewToken || !previewSignature || previewSignature !== signature) {
        return showToast('업로드 전에 현재 파일/시트/옵션으로 사전검증을 먼저 수행하세요.', true);
      }
      const modeLabelForConfirm = replaceExisting ? '기존자료 삭제 후 업로드' : '기존자료 유지 + 추가 업로드';
      const finalConfirmed = await askExcelConfirm(
        `사전검증이 완료되었습니다.\n파일: ${file.name}\n시트: ${selectedSheet}\n모드: ${modeLabelForConfirm}\n최종 업로드를 진행할까요?`,
        '업로드',
      );
      if (!finalConfirmed) return;
    }
    const modeLabel = isPreview ? '사전검증' : replaceExisting ? '교체 업로드' : '추가 업로드';
    if (importResultEl) {
      importResultEl.classList.add('hidden');
      importResultEl.replaceChildren();
    }
    const fd = new FormData();
    fd.append('file', file);
    fd.append('replace_existing', replaceExisting ? 'true' : 'false');
    fd.append('sheet_name', selectedSheet);
    if (!isPreview && previewToken) fd.append('preview_token', previewToken);
    const endpoint = isPreview ? '/api/v1/assets/import-excel/preview' : '/api/v1/assets/import-excel';
    try {
      applyBusyState(isPreview ? 'preview' : 'upload');
      const result = await api(endpoint, { method: 'POST', body: fd });
      renderImportResult(result, modeLabel, isPreview);
      if (Array.isArray(result?.errors) && result.errors.length > 0) {
        if (isPreview) {
          previewFailed = true;
          previewToken = null;
          previewSignature = '';
          if (previewStateEl) previewStateEl.textContent = '사전검증 실패: 오류를 수정한 뒤 다시 검증하세요.';
          if (previewMetaEl) previewMetaEl.textContent = '검증 이력 없음';
          renderStepState();
        }
        showToast(`${modeLabel} 실패: 오류 ${result.errors.length}건`, true);
        return;
      }
      if (isPreview) {
        previewToken = String(result?.preview_token || '');
        previewSignature = currentSignature(file);
        previewFailed = false;
        uploadCompleted = false;
        if (previewStateEl) previewStateEl.textContent = previewToken ? '사전검증 완료: 업로드 가능합니다.' : '사전검증 토큰 발급 실패';
        if (previewMetaEl) {
          const now = new Date();
          previewMetaEl.textContent = previewToken
            ? `검증완료: ${now.toLocaleString('ko-KR')} / 파일 ${file.name} / 시트 ${selectedSheet}`
            : '검증 이력 없음';
        }
        renderStepState();
        showToast(`${modeLabel} 완료: ${result.imported_count}건 등록 가능`);
        return;
      }
      uploadCompleted = true;
      renderStepState();
      showToast(`${modeLabel} 완료: ${result.imported_count}건 등록`);
      form.reset();
      selectedFile = null;
      clearPreviewState();
      updateSelectedFileLabel(null);
      resetSheetOptions();
    } catch (e) {
      showToast(e.message, true);
    } finally {
      applyBusyState('');
    }
  };

  const acceptFile = (file) => {
    if (!file) return;
    if (!file.name.toLowerCase().endsWith('.xlsx')) {
      showToast('xlsx 파일만 업로드할 수 있습니다.', true);
      return;
    }
    selectedFile = file;
    clearPreviewState();
    updateSelectedFileLabel(file);
    resetSheetOptions();
    renderStepState();
    loadSheetOptions(file)
      .then(() => renderStepState())
      .catch((e) => showToast(e.message, true));
  };

  const preventDefaults = (event) => {
    event.preventDefault();
    event.stopPropagation();
  };

  ['dragenter', 'dragover', 'dragleave', 'drop'].forEach((eventName) => {
    dropzone.addEventListener(eventName, preventDefaults);
  });

  dropzone.addEventListener('click', () => {
    if (busyMode) return;
    fileInput.click();
  });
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

  previewBtn?.addEventListener('click', () => runImport(true));
  modeSelect?.addEventListener('change', () => {
    clearPreviewState();
    updateReplaceWarning();
  });
  sheetSelect?.addEventListener('change', clearPreviewState);
  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    await runImport(false);
  });
  updateReplaceWarning();
  renderStepState();
}

