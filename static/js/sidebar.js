// static/js/sidebar.js
document.addEventListener('DOMContentLoaded', () => {
  const sidebar = document.getElementById('sidebar');
  const toggle = document.getElementById('sidebarCollapse');
  const mobileToggle = document.getElementById('mobileToggle');
  const page = document.getElementById('page-content');

  function toggleSidebar() {
    if (!sidebar) return;
    sidebar.classList.toggle('open');
    if (sidebar.classList.contains('open')) page.style.marginLeft = '240px';
    else page.style.marginLeft = '';
  }

  if (toggle) toggle.addEventListener('click', toggleSidebar);
  if (mobileToggle) mobileToggle.addEventListener('click', toggleSidebar);

  document.addEventListener('click', (e) => {
    if (!sidebar || !sidebar.classList.contains('open')) return;
    if (window.innerWidth > 768) return;
    if (!sidebar.contains(e.target) && !e.target.closest('#mobileToggle')) {
      sidebar.classList.remove('open');
      page.style.marginLeft = '';
    }
  });
});
