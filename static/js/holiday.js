// Group Holiday poll - availability form, live totals and table.
// All rendering is client-side from window.HOLIDAY.state so a save can refresh
// the cards/table in place without a page reload (keeps scroll position).
(function () {
    'use strict';

    var cfg = window.HOLIDAY;
    var state = cfg.state;
    var weekends = cfg.weekends;

    var form = document.getElementById('holidayForm');
    var familySelect = document.getElementById('familySelect');
    var submitBtn = document.getElementById('submitBtn');
    var noteInput = document.getElementById('noteInput');
    var lastUpdated = document.getElementById('lastUpdated');
    var formError = document.getElementById('formError');
    var saving = false;

    function esc(s) {
        return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
            return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
        });
    }

    function plural(n, one, many) { return n + ' ' + (n === 1 ? one : many); }

    // ---- Totals cards ---------------------------------------------------
    function renderCards() {
        var min = state.min_people;
        var minFam = state.min_families;
        var html = state.totals.map(function (t) {
            var pct = Math.min(100, Math.round(t.people / min * 100));
            var needs = [];
            if (t.need_people) needs.push(plural(t.need_people, 'more person', 'more people'));
            if (t.need_families) needs.push(plural(t.need_families, 'more family', 'more families'));
            var status = t.min_reached
                ? '<span class="badge text-bg-success">Minimum reached ✓</span>'
                : '<span class="badge text-bg-warning text-wrap text-start">Not enough yet (need ' + needs.join(', ') + ')</span>';
            var tick = function (ok) { return ok ? ' <span class="text-success">✓</span>' : ''; };
            var lead = '';
            var multi = state.totals.length > 1;
            if (multi && t.leading) lead = '<span class="badge text-bg-primary">🏆 Currently leading</span>';
            else if (multi && t.tied) lead = '<span class="badge text-bg-info">Tied for the lead</span>';
            return '<div class="col-12' + (multi ? ' col-md-6' : '') + '">' +
                '<div class="card wk-card h-100 ' + (multi && t.leading ? 'leading' : '') + '">' +
                '<div class="card-body">' +
                '<div class="d-flex justify-content-between align-items-start gap-2 mb-1">' +
                '<div><div class="fw-bold">' + esc(t.name) + '</div>' +
                '<div class="text-muted small">' + esc(t.dates) + '</div>' +
                (t.label ? '<span class="badge text-bg-light border mt-1">' + esc(t.label) + '</span>' : '') +
                '</div>' + lead + '</div>' +
                '<div class="d-flex align-items-baseline gap-2 my-2">' +
                '<span class="wk-count">' + t.people + '</span>' +
                '<span class="text-muted">/ ' + min + ' people minimum' + tick(!t.need_people) + '</span></div>' +
                '<div class="progress mb-2" role="progressbar" aria-valuenow="' + t.people + '" aria-valuemin="0" aria-valuemax="' + min + '">' +
                '<div class="progress-bar ' + (t.min_reached ? 'bg-success' : '') + '" style="width:' + pct + '%"></div></div>' +
                '<div class="d-flex justify-content-between align-items-center flex-wrap gap-1">' +
                '<span class="small text-muted">' + t.families + ' / ' + minFam + ' families minimum' + tick(!t.need_families) + '</span>' +
                status + '</div>' +
                '</div></div></div>';
        }).join('');
        document.getElementById('totalsCards').innerHTML = html;
        document.getElementById('respondedCount').textContent =
            state.responded + ' of ' + state.family_count + ' families have responded';
    }

    // ---- Responses table ------------------------------------------------
    function cell(r, key) {
        if (!r) return '<span class="awaiting">Awaiting response</span>';
        if (r[key + '_available'] === 'yes')
            return '<span class="text-success fw-semibold">✓ ' + plural(r[key + '_people'], 'person', 'people') + '</span>';
        return '<span class="text-muted">✗ Can\'t make it</span>';
    }

    function renderTable() {
        document.getElementById('holidayRows').innerHTML = state.rows.map(function (row) {
            var r = row.response;
            return '<tr><td class="fw-semibold">' + esc(row.family.replace(/ and family$/, '')) + '</td>' +
                weekends.map(function (wk) { return '<td>' + cell(r, wk.key) + '</td>'; }).join('') +
                '<td class="note-cell">' + (r && r.note ? esc(r.note) : '') + '</td>' +
                '<td class="small text-muted">' + (r ? esc(r.updated_display) : '') + '</td>' +
                (cfg.isAdmin ? '<td class="text-end">' + (r ? '<button type="button" class="btn btn-sm btn-outline-danger py-0 delete-btn" data-family="' +
                    esc(row.family) + '" title="Delete this response">🗑</button>' : '') + '</td>' : '') +
                '</tr>';
        }).join('');
        document.getElementById('holidayTotalsRow').innerHTML = '<td>Total</td>' +
            state.totals.map(function (t) {
                return '<td>' + plural(t.people, 'person', 'people') + ' · ' + plural(t.families, 'family', 'families') + '</td>';
            }).join('') + '<td></td><td></td>' + (cfg.isAdmin ? '<td></td>' : '');
    }

    // ---- Costs + per-family commitment ----------------------------------
    var committing = false;

    function shortName(f) { return f.replace(/ and family$/, ''); }

    function renderCosts() {
        if (!cfg.hasAccommodation) return;
        var b = state.booking;
        var heads = plural(b.heads, 'person', 'people');
        document.querySelectorAll('.js-heads').forEach(function (el) {
            el.textContent = 'the ' + heads + ' who\'ve said yes';
        });

        var summary;
        if (!b.total) {
            summary = '<div class="alert alert-info small mb-3">⏳ <strong>Final costs to follow.</strong> ' +
                'Once we have the price and the deposit from Real Farms, ' +
                'it\'s split across the ' + heads + ' who\'ve said yes, and each family\'s share shows below.</div>';
        } else {
            var tile = function (label, value, sub) {
                return '<div class="col-6 col-md-3"><div class="cost-tile"><div class="small text-muted">' + label +
                    '</div><div class="cost-figure">' + esc(value || 'TBC') + '</div>' +
                    (sub ? '<div class="small text-muted">' + sub + '</div>' : '') + '</div></div>';
            };
            var parts = [esc(b.quote) + ' accommodation'].concat(cfg.costs.extras.map(function (x) {
                return '£' + x.amount + ' ' + esc(x.label);
            }));
            summary = '<div class="row g-2 mb-3">' +
                tile('Total to pay now', b.total, parts.join(' + ') + '<br><strong>due ' + esc(cfg.costs.due) + '</strong>') +
                tile('Security deposit', b.deposit, 'refundable · paid now, on top') +
                tile('Per person (about)', b.per_person, 'accommodation · ' + heads) +
                tile('Deposit per person', b.per_person_deposit, 'refunded after the stay') +
                '</div>';
        }
        document.getElementById('costSummary').innerHTML = summary;

        var going = state.rows.filter(function (row) { return row.going; });
        var rows = going.map(function (row) {
            var c = row.commitment;
            var share = row.cost && row.cost.total
                ? '<div class="fw-semibold">' + esc(row.cost.total) + '</div>' +
                  (row.cost.deposit ? '<div class="small text-muted">' + '+ ' + esc(row.cost.deposit) + ' refundable deposit</div>'
                      : '<div class="small text-muted">not in the deposit split</div>')
                : '<span class="text-muted">TBC</span>';
            var note = '';
            if (c) {
                note = '<div class="small text-success">Confirmed ' + esc(c.at_display) + '</div>';
            } else if (!b.confirm_open) {
                note = '<div class="small text-muted">' + (b.total ? 'Not confirmed yet' : 'Opens once costs are in') + '</div>';
            }
            return '<tr class="' + (c ? 'committed' : '') + '">' +
                '<td class="fw-semibold">' + esc(shortName(row.family)) + '</td>' +
                '<td class="text-center">' + row.people + '</td>' +
                '<td class="text-end text-nowrap">' + share + '</td>' +
                '<td class="text-end text-nowrap">' + (row.cost && row.cost.paid !== '£0.00' && row.cost.paid
                    ? esc(row.cost.paid) : '<span class="text-muted">–</span>') + '</td>' +
                '<td class="text-end text-nowrap fw-semibold">' + (row.cost && row.cost.balance ? esc(row.cost.balance) : '<span class="text-muted">TBC</span>') + '</td>' +
                '<td class="text-center"><input type="checkbox" class="form-check-input commit-box" data-family="' +
                    esc(row.family) + '"' + (c ? ' checked' : '') + (b.confirm_open && !committing ? '' : ' disabled') +
                    ' aria-label="' + esc(shortName(row.family)) + ' commits to paying">' + note + '</td></tr>';
        }).join('');
        if (!going.length) rows = '<tr><td colspan="6" class="text-muted">No families have said yes yet.</td></tr>';
        document.getElementById('commitRows').innerHTML = rows;
        document.getElementById('commitTotal').innerHTML = !b.total ? '' :
            '<td>Total</td><td class="text-center">' + b.heads + '</td><td class="text-end">' + esc(b.shares_total) +
            '</td><td class="text-end">' + esc(b.deposits_paid) +
            (b.deposit_gap ? '<div class="small fw-normal text-muted deposit-gap">of ' + esc(b.deposit) + ' · ' +
                esc(b.deposit_gap) + ' covered by ' + esc(b.deposit_covered_by) + '</div>' : '') +
            '</td><td class="text-end">' + esc(b.shares_total) + '</td><td></td>';
        document.getElementById('commitCount').textContent =
            b.committed + ' of ' + b.going_families + ' families confirmed';

        var bf = document.getElementById('bookingForm');
        if (bf && !bf.contains(document.activeElement)) {
            document.getElementById('bookingTotal').value = b.total_raw;
            document.getElementById('bookingDeposit').value = b.deposit_raw;
            document.getElementById('bookingOpen').checked = b.confirm_open;
        }
    }

    function postJson(path, payload) {
        return fetch(cfg.apiBase + path, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload || {})
        })
            .then(function (res) { return res.json().then(function (body) { return { ok: res.ok, body: body }; }); })
            .then(function (r) {
                if (!r.ok || !r.body.ok) throw new Error((r.body && r.body.error) || 'Could not save - please try again.');
                return r.body;
            });
    }

    if (cfg.hasAccommodation) {
        document.getElementById('commitRows').addEventListener('change', function (e) {
            var box = e.target.closest('.commit-box');
            if (!box) return;
            var family = box.getAttribute('data-family');
            var row = state.rows.filter(function (r) { return r.family === family; })[0];
            var amount = row && row.cost && row.cost.total ? ' (' + row.cost.total + ')' : '';
            var msg = box.checked
                ? 'Confirm that ' + shortName(family) + '\'s family is happy to proceed and commits to paying its share' + amount +
                  '?' + (row && row.cost && row.cost.deposit
                      ? '\n\nThe refundable security deposit is separate (' + row.cost.deposit + ').' : '')
                : 'Remove the confirmation for ' + shortName(family) + '\'s family?';
            if (!confirm(msg)) { box.checked = !box.checked; return; }
            committing = true;
            renderCosts();
            postJson('/api/commit', { family: family, committed: box.checked })
                .then(function (body) {
                    state = body.state;
                    toast(box.checked ? 'Thank you – ' + shortName(family) + '\'s family is confirmed.' : 'Confirmation removed.');
                })
                .catch(function (err) { alert(err.message); })
                .finally(function () { committing = false; renderAll(); });
        });

        var bookingForm = document.getElementById('bookingForm');
        if (bookingForm) {
            bookingForm.addEventListener('submit', function (e) {
                e.preventDefault();
                var btn = document.getElementById('bookingSave');
                btn.disabled = true;
                postJson('/api/booking', {
                    total: document.getElementById('bookingTotal').value,
                    deposit: document.getElementById('bookingDeposit').value,
                    confirm_open: document.getElementById('bookingOpen').checked
                })
                    .then(function (body) {
                        state = body.state;
                        document.activeElement && document.activeElement.blur();
                        renderAll();
                        toast('Booking costs saved.');
                    })
                    .catch(function (err) { alert(err.message); })
                    .finally(function () { btn.disabled = false; });
            });
        }
    }

    // ---- Image pop-up (courtyard photo, cottage plan) ---------------------
    var imageModal = document.getElementById('imageModal');
    if (imageModal) {
        var zoomBtn = document.getElementById('imageZoom');
        var modalImg = document.getElementById('imageModalImg');
        var setZoom = function (on) {
            imageModal.classList.toggle('zoomed', on);
            zoomBtn.textContent = on ? 'Zoom out' : 'Zoom in';
        };
        var toggleZoom = function () { setZoom(!imageModal.classList.contains('zoomed')); };
        imageModal.addEventListener('show.bs.modal', function (e) {
            var link = e.relatedTarget;
            setZoom(false);
            modalImg.src = link.href;
            modalImg.alt = link.querySelector('img').alt;
            document.getElementById('imageModalTitle').textContent = link.getAttribute('data-title');
        });
        zoomBtn.addEventListener('click', toggleZoom);
        modalImg.addEventListener('click', toggleZoom);
    }

    function renderAll() { renderCards(); renderTable(); renderCosts(); }

    // ---- Form -----------------------------------------------------------
    function radio(key, val) { return document.getElementById(key + (val === 'yes' ? 'Yes' : 'No')); }
    function peopleInput(key) { return document.getElementById(key + 'People'); }
    function chosen(key) {
        var el = form.querySelector('input[name="' + key + '_available"]:checked');
        return el ? el.value : null;
    }

    function syncPeopleEnabled() {
        weekends.forEach(function (wk) {
            var inp = peopleInput(wk.key);
            var yes = chosen(wk.key) === 'yes';
            inp.disabled = !yes;
            inp.required = yes;
            if (!yes) inp.value = '';
        });
    }

    function isValid() {
        if (!familySelect.value) return false;
        return weekends.every(function (wk) {
            var c = chosen(wk.key);
            if (!c) return false;
            if (c === 'no') return true;
            var n = parseInt(peopleInput(wk.key).value, 10);
            return n >= 1 && n <= cfg.maxPeople;
        });
    }

    function updateSubmitState() { submitBtn.disabled = saving || !isValid(); }

    function findResponse(family) {
        for (var i = 0; i < state.rows.length; i++)
            if (state.rows[i].family === family) return state.rows[i].response;
        return null;
    }

    function loadFamily() {
        formError.classList.add('d-none');
        var r = findResponse(familySelect.value);
        weekends.forEach(function (wk) {
            radio(wk.key, 'yes').checked = !!(r && r[wk.key + '_available'] === 'yes');
            radio(wk.key, 'no').checked = !!(r && r[wk.key + '_available'] === 'no');
        });
        syncPeopleEnabled();
        weekends.forEach(function (wk) {
            if (r && r[wk.key + '_available'] === 'yes') peopleInput(wk.key).value = r[wk.key + '_people'];
        });
        noteInput.value = r ? (r.note || '') : '';
        lastUpdated.textContent = r ? 'Last updated ' + r.updated_display : '';
        submitBtn.textContent = r ? 'Update my response' : 'Submit';
        updateSubmitState();
    }

    familySelect.addEventListener('change', loadFamily);
    form.addEventListener('change', function (e) {
        if (e.target.type === 'radio') {
            syncPeopleEnabled();
            var key = e.target.name.replace('_available', '');
            if (e.target.value === 'yes') peopleInput(key).focus();
        }
        updateSubmitState();
    });
    form.addEventListener('input', updateSubmitState);

    form.addEventListener('submit', function (e) {
        e.preventDefault();
        if (!isValid() || saving) return;
        saving = true;
        updateSubmitState();
        formError.classList.add('d-none');

        var payload = { family: familySelect.value, note: noteInput.value };
        weekends.forEach(function (wk) {
            payload[wk.key + '_available'] = chosen(wk.key);
            payload[wk.key + '_people'] = peopleInput(wk.key).value || 0;
        });
        var wasUpdate = !!findResponse(familySelect.value);

        fetch(cfg.apiBase + '/api/respond', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        })
            .then(function (res) { return res.json().then(function (body) { return { ok: res.ok, body: body }; }); })
            .then(function (r) {
                if (!r.ok || !r.body.ok) throw new Error((r.body && r.body.error) || 'Could not save - please try again.');
                state = r.body.state;
                renderAll();
                loadFamily();
                document.getElementById('holidayToastBody').textContent =
                    wasUpdate ? 'Response updated — thank you!' : 'Response saved — thank you!';
                bootstrap.Toast.getOrCreateInstance(document.getElementById('holidayToast')).show();
            })
            .catch(function (err) {
                formError.textContent = err.message || 'Could not save - please try again.';
                formError.classList.remove('d-none');
            })
            .finally(function () { saving = false; updateSubmitState(); });
    });

    // ---- Admin: delete one / clear all ----------------------------------
    function toast(msg) {
        document.getElementById('holidayToastBody').textContent = msg;
        bootstrap.Toast.getOrCreateInstance(document.getElementById('holidayToast')).show();
    }

    function adminPost(path, payload, okMsg) {
        return fetch(cfg.apiBase + path, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload || {})
        })
            .then(function (res) { return res.json().then(function (body) { return { ok: res.ok, body: body }; }); })
            .then(function (r) {
                if (!r.ok || !r.body.ok) throw new Error((r.body && r.body.error) || 'Request failed.');
                state = r.body.state;
                renderAll();
                loadFamily();
                toast(okMsg(r.body));
            })
            .catch(function (err) { alert(err.message || 'Request failed.'); });
    }

    if (cfg.isAdmin) {
        document.getElementById('holidayRows').addEventListener('click', function (e) {
            var btn = e.target.closest('.delete-btn');
            if (!btn) return;
            var family = btn.getAttribute('data-family');
            if (!confirm('Delete the response from ' + family + '?')) return;
            btn.disabled = true;
            adminPost('/api/delete', { family: family }, function () { return 'Deleted ' + family + '.'; });
        });
        document.getElementById('clearAllBtn').addEventListener('click', function () {
            if (!confirm('Delete ALL responses? This cannot be undone.')) return;
            var b = this;
            b.disabled = true;
            adminPost('/api/clear', {}, function (body) {
                return 'Cleared ' + body.removed + ' response' + (body.removed === 1 ? '' : 's') + '.';
            }).finally(function () { b.disabled = false; });
        });
    }

    // Pick up other families' answers while the page stays open.
    setInterval(function () {
        if (saving || committing || document.hidden) return;
        fetch(cfg.apiBase + '/api/state')
            .then(function (res) { return res.ok ? res.json() : null; })
            .then(function (s) { if (s) { state = s; renderAll(); } })
            .catch(function () {});
    }, 30000);

    // Collapse caret
    var collapseEl = document.getElementById('strategyCollapse');
    var toggleBtn = document.querySelector('[data-bs-target="#strategyCollapse"]');
    collapseEl.addEventListener('show.bs.collapse', function () { toggleBtn.textContent = toggleBtn.textContent.replace('▸', '▾'); });
    collapseEl.addEventListener('hide.bs.collapse', function () { toggleBtn.textContent = toggleBtn.textContent.replace('▾', '▸'); });

    renderAll();
    loadFamily();
})();
