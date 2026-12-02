// Christmas Lunch 2026 "All orders" table: Family and Name stay frozen on the
// left (position: sticky in xmas_preorder.css). Name has to stick exactly at
// the right edge of Family, and the table decides Family's width from its
// content, so measure it and hand it to the CSS. Re-run after the summary is
// re-fetched (xmas_preorder.js) and on resize.
window.xpSyncFrozen = function () {
    const table = document.getElementById('xpOrders');
    const fam = table && table.querySelector('th.xp-col-fam');
    if (fam) table.style.setProperty('--xp-fam-w', fam.getBoundingClientRect().width + 'px');
};
window.addEventListener('resize', () => window.xpSyncFrozen());
document.addEventListener('DOMContentLoaded', () => window.xpSyncFrozen());
