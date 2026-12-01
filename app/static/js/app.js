// Kliensoldali interakciók: élő zseton-kalkulátor, idempotencia UUID, drawer, szűrő, kivetítő SSE

(() => {
  // 1. Live return calculator + idempotency key for pick forms
  document.querySelectorAll("[data-pick-form]").forEach((form) => {
    const stakeInput = form.querySelector("[data-stake]");
    const returnEl = form.querySelector("[data-return]");
    const reqIdInput = form.querySelector("[data-client-req-id]");

    if (reqIdInput && !reqIdInput.value && window.crypto?.randomUUID) {
      reqIdInput.value = window.crypto.randomUUID();
    }

    const update = () => {
      const selected = form.querySelector(
        "input[name=outcome_id]:checked, select[name=outcome_id] option:checked"
      );
      const stake = Number(stakeInput?.value || 0);
      if (!selected?.value || stake <= 0 || !returnEl) {
        if (returnEl) returnEl.textContent = "—";
        return;
      }
      const model = form.dataset.pricingModel;
      let odds = 1;
      if (model === "pool") {
        const total = Number(form.dataset.totalPool || 0);
        const side = Number(selected.dataset.sidePool || 0);
        odds = (total + stake) / (side + stake);
      } else {
        odds = Number(selected.dataset.odds || 1);
      }
      const est = Math.floor(stake * odds);
      const unit = form.dataset.tokenUnit || "zseton";
      returnEl.textContent = `${est.toLocaleString("hu-HU")} ${unit}`;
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
  const pricingSelect = document.querySelector("[data-pricing-select]");
  if (pricingSelect) {
    const rowsWrap = document.querySelector("[data-outcome-rows]");
    const editorBlock = document.querySelector("[data-outcome-editor]");
    const syncMode = () => {
      const val = pricingSelect.value;
      const isDynamic = val === "people_dynamic";
      const isFixed = val === "fixed";
      if (editorBlock) editorBlock.hidden = isDynamic;
      rowsWrap?.querySelectorAll("[data-odds-input]").forEach((inp) => {
        inp.hidden = !isFixed;
        inp.disabled = !isFixed || isDynamic;
      });
      rowsWrap?.querySelectorAll("[data-label-input]").forEach((inp) => {
        inp.disabled = isDynamic;
      });
    };
    pricingSelect.addEventListener("change", syncMode);
    document.querySelector("[data-add-outcome]")?.addEventListener("click", () => {
      const row = document.createElement("div");
      row.className = "row-between";
      row.style.marginBottom = "8px";
      row.innerHTML = `
        <input name="outcome_label" required placeholder="Kimenetel" data-label-input style="flex:2">
        <input name="outcome_odds" type="number" step="0.01" min="1.01" max="100" value="2.00" data-odds-input style="flex:1">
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
              <span class="proj-balance">${Number(r.balance).toLocaleString("hu-HU")}</span>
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
              <h3>${escapeHtml(q.question_hu)}</h3>
              <div class="proj-q-outcomes">
                ${q.outcomes
                  .map(
                    (o) => `
                    <div class="proj-q-item">
                      <div class="proj-q-out">
                        <span>${escapeHtml(o.label_hu)}</span>
                        <strong>${Number(o.share_pct)}%</strong>
                      </div>
                      <div class="proj-q-bar"><div style="width:${o.share_pct}%"></div></div>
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

    const showBanner = (payload) => {
      const banner = document.querySelector("[data-proj-banner]");
      if (!banner) return;
      banner.querySelector("[data-banner-q]").textContent = payload.question_hu || "";
      banner.querySelector("[data-banner-a]").textContent = payload.winning_label_hu || "";
      const meta = payload.top_winner_name
        ? `${payload.winners_count} vendég eltalálta · Legnagyobb találat: ${payload.top_winner_name} (+${Number(payload.top_payout).toLocaleString("hu-HU")} zseton)`
        : `${payload.winners_count} nyertes tipp kiértékelve!`;
      banner.querySelector("[data-banner-meta]").textContent = meta;
      banner.classList.add("visible");
      clearTimeout(bannerTimer);
      bannerTimer = setTimeout(() => banner.classList.remove("visible"), 11000);
    };

    const escapeHtml = (str) =>
      String(str ?? "")
        .replaceAll("&", "&amp;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;");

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

    // Gentle polling fallback every 8s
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
