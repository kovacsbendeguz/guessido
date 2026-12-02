// Kliensoldali interakciók: élő pont-kalkulátor, idempotencia UUID, drawer, szűrő, kivetítő SSE

(() => {
  // 1. Live points preview + idempotency key for pick forms
  document.querySelectorAll("[data-pick-form]").forEach((form) => {
    const returnEl = form.querySelector("[data-return]");
    const reqIdInput = form.querySelector("[data-client-req-id]");

    if (reqIdInput && !reqIdInput.value && window.crypto?.randomUUID) {
      reqIdInput.value = window.crypto.randomUUID();
    }

    const update = () => {
      const checkedTok = form.querySelector("input[name=tokens]:checked");
      const tokens = Number(checkedTok?.value || 0);
      const ppt = Number(form.dataset.pointsPerToken || 1);
      const unit = form.dataset.pointsUnit || "pt";
      if (!returnEl) return;
      if (tokens <= 0) {
        returnEl.textContent = "—";
        return;
      }
      returnEl.textContent = `+${tokens * ppt} ${unit}`;
    };

    form.addEventListener("input", update);
    form.addEventListener("change", update);
    form.addEventListener("submit", () => {
      const btn = form.querySelector("button[type=submit]");
      if (btn) btn.disabled = true;
    });
    update();
  });

  // 2. Drawer open/close
  const drawer = document.querySelector("[data-drawer]");
  const backdrop = document.querySelector("[data-drawer-backdrop]");
  const toggleDrawer = (open) => {
    if (!drawer || !backdrop) return;
    drawer.classList.toggle("open", open);
    backdrop.classList.toggle("open", open);
    drawer.setAttribute("aria-hidden", String(!open));
    if (open) drawer.querySelector("input:not([type=hidden])")?.focus();
  };
  document.querySelectorAll("[data-drawer-open]").forEach((btn) =>
    btn.addEventListener("click", () => toggleDrawer(true))
  );
  document.querySelectorAll("[data-drawer-close]").forEach((btn) =>
    btn.addEventListener("click", () => toggleDrawer(false))
  );
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") toggleDrawer(false);
  });

  // 3. Copy-to-clipboard buttons
  document.querySelectorAll("[data-copy-text]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const text = btn.dataset.copyText;
      if (!text) return;
      try {
        await navigator.clipboard.writeText(text);
        const orig = btn.textContent;
        btn.textContent = `${btn.dataset.copiedLabel || "Másolva"} ✓`;
        setTimeout(() => (btn.textContent = orig), 1800);
      } catch {
        window.prompt("Másold ki innen:", text);
      }
    });
  });

  // 4. Confirm dialogs
  document.querySelectorAll("[data-confirm]").forEach((el) => {
    el.addEventListener("submit", (e) => {
      if (!window.confirm(el.dataset.confirm)) e.preventDefault();
    });
  });

  // 5. Wizard Step 2: Question bank category filter & recommended pack preset
  const bankGrid = document.querySelector("[data-question-bank]");
  if (bankGrid) {
    const countEl = document.querySelector("[data-selected-count]");
    const syncCount = () => {
      const checked = bankGrid.querySelectorAll("input[name=template_ids]:checked").length;
      if (countEl) countEl.textContent = String(checked);
    };
    bankGrid.addEventListener("change", syncCount);
    syncCount();

    document.querySelectorAll("[data-cat-filter]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const cat = btn.dataset.catFilter;
        document.querySelectorAll("[data-cat-filter]").forEach((b) => b.classList.remove("btn-primary"));
        btn.classList.add("btn-primary");
        bankGrid.querySelectorAll("[data-template-card]").forEach((card) => {
          card.hidden = cat !== "all" && card.dataset.category !== cat;
        });
      });
    });

    document.querySelector("[data-select-favorites]")?.addEventListener("click", () => {
      let picked = 0;
      bankGrid.querySelectorAll("[data-template-card]").forEach((card) => {
        const cb = card.querySelector("input[type=checkbox]");
        if (!cb || cb.disabled) return;
        const fav = card.dataset.favorite === "1";
        if (fav && picked < 12) {
          cb.checked = true;
          picked += 1;
        }
      });
      syncCount();
    });
  }

  // 6. Couple Event Manager: dynamic outcome editor
  const answerModeSelect = document.querySelector("[data-answer-mode-select]");
  if (answerModeSelect) {
    const rowsWrap = document.querySelector("[data-outcome-rows]");
    const editorBlock = document.querySelector("[data-outcome-editor]");
    const syncMode = () => {
      const isDynamic = answerModeSelect.value === "people_dynamic";
      if (editorBlock) editorBlock.hidden = isDynamic;
      rowsWrap?.querySelectorAll("[data-label-input]").forEach((inp) => {
        inp.disabled = isDynamic;
      });
    };
    answerModeSelect.addEventListener("change", syncMode);
    document.querySelector("[data-add-outcome]")?.addEventListener("click", () => {
      const row = document.createElement("div");
      row.className = "row-between";
      row.style.marginBottom = "8px";
      row.innerHTML = `
        <input name="outcome_label" required placeholder="Válaszlehetőség" data-label-input style="flex:1">
        <button type="button" class="btn btn-danger btn-sm" data-remove-row>×</button>
      `;
      row.querySelector("[data-remove-row]").addEventListener("click", () => row.remove());
      rowsWrap.appendChild(row);
      syncMode();
    });
    syncMode();
  }

  // 7. Projector live updates (SSE + automatic polling fallback)
  const projRoot = document.querySelector("[data-projector-root]");
  if (projRoot) {
    const streamUrl = projRoot.dataset.streamUrl;
    const stateUrl = projRoot.dataset.stateUrl;
    let lastAnnId = Number(projRoot.dataset.lastAnnouncementId || 0);
    let bannerTimer = null;

    const escapeHtml = (str) =>
      String(str ?? "")
        .replaceAll("&", "&amp;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;");

    const showBanner = (payload) => {
      const banner = document.querySelector("[data-proj-banner]");
      if (!banner) return;
      banner.querySelector("[data-banner-q]").textContent = payload.question_hu || "";
      banner.querySelector("[data-banner-a]").textContent = payload.winning_label_hu || "";
      const meta = payload.top_winner_name
        ? `${payload.winners_count} telitalálat · Legnagyobb: ${payload.top_winner_name} (+${Number(payload.top_points)} pont)`
        : `${payload.winners_count} telitalálat rögzítve!`;
      banner.querySelector("[data-banner-meta]").textContent = meta;
      banner.classList.add("visible");
      clearTimeout(bannerTimer);
      bannerTimer = setTimeout(() => banner.classList.remove("visible"), 11000);
    };

    const renderState = (state) => {
      const gCount = document.querySelector("[data-proj-guests]");
      const pCount = document.querySelector("[data-proj-picks]");
      if (gCount) gCount.textContent = String(state.guests_count);
      if (pCount) pCount.textContent = String(state.picks_count);

      const list = document.querySelector("[data-proj-leaders]");
      if (list) {
        list.innerHTML = state.leaders
          .map(
            (r) => `
            <li class="proj-leader-row ${r.rank <= 3 ? "top-" + r.rank : ""}">
              <span class="proj-rank">${r.rank}</span>
              <span class="proj-name">${escapeHtml(r.name)}</span>
              <span class="proj-balance">${Number(r.points)} pt</span>
            </li>`
          )
          .join("");
      }

      const qWrap = document.querySelector("[data-proj-questions]");
      if (qWrap) {
        qWrap.innerHTML = state.open_predictions
          .map(
            (q) => `
            <div class="proj-q-card">
              <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:6px;font-size:0.86rem;opacity:0.82;">
                <strong>${escapeHtml(q.stars)} · ${Number(q.points_per_token)} pt/zseton</strong>
                <span class="num">${Number(q.pick_count)} tipp</span>
              </div>
              <h3>${escapeHtml(q.question_hu)}</h3>
              <div class="proj-q-outcomes">
                ${q.outcomes
                  .map(
                    (o) => `
                    <div class="proj-q-item">
                      <div class="proj-q-out">
                        <span>${escapeHtml(o.label_hu)}</span>
                      </div>
                    </div>`
                  )
                  .join("")}
              </div>
            </div>`
          )
          .join("");
      }

      const newest = state.announcements?.[0];
      if (newest && newest.id > lastAnnId && newest.kind === "resolved") {
        lastAnnId = newest.id;
        showBanner(newest.payload);
      }
    };

    if (window.EventSource && streamUrl) {
      const connectSse = () => {
        const es = new EventSource(streamUrl);
        es.addEventListener("state", (ev) => {
          try {
            renderState(JSON.parse(ev.data));
          } catch {}
        });
        es.onerror = () => {
          es.close();
          setTimeout(connectSse, 3000);
        };
      };
      connectSse();
    }

    if (stateUrl) {
      setInterval(async () => {
        try {
          const resp = await fetch(stateUrl, { cache: "no-store" });
          if (resp.ok) renderState(await resp.json());
        } catch {}
      }, 8000);
    }
  }
})();
