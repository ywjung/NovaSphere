async function bootstrapPage() {
  applyCommonSidebarNav();
  initSidebarToggle();
  setActiveMenu();
  await mountAuthSection();
  const page = document.body.dataset.page;
  if (page === 'dashboard') initDashboard();
  if (page === 'reference') initReferencePage();
  if (page === 'reference-groups') initReferenceGroupsPage();
  if (page === 'asset-create') initAssetCreatePage();
  if (page === 'asset-list') initAssetListPage();
  if (page === 'excel') initExcelPage();
  if (page === 'license-excel') initLicenseExcelPage();
  if (page === 'license-create') initLicenseCreatePage();
  if (page === 'license-list') initLicenseListPage();
}

bootstrapPage();
