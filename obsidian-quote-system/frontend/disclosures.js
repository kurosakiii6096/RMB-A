(function () {
  "use strict";

  const configuredApi = String(
    new URLSearchParams(window.location.search).get("api") ||
    window.OBSIDIAN_API_BASE_URL || "http://127.0.0.1:8000"
  ).trim().replace(/\/$/, "");
  let activeApi;

  const sources = [
    ["all", "全部"],
    ["announcement", "公司公告"],
    ["news", "财经新闻"],
    ["hot", "实时热点"],
    ["policy", "政策与监管"],
    ["industry", "行业产销"],
    ["social", "社交事件"],
  ];
  const state = {
    items: [], query: "", source: "all", category: "all",
    result: null, loaded: false, pending: false, reading: null,
    counts: {}, categories: {}, hotItems: [], nextOffset: null,
  };

  function $(selector) {
    return document.querySelector(selector);
  }

  function element(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text) node.textContent = text;
    return node;
  }

  function sourceKind(item) {
    if (item.source === "巨潮资讯") return "announcement";
    if (item.source === "东方财富新闻" || item.source === "Google 新闻") return "news";
    if (item.source === "政策与监管") return "policy";
    if (item.source === "行业产销数据") return "industry";
    if (item.source === "微博公开索引") return "social";
    return "hot";
  }

  function safeUrl(value) {
    try {
      const url = new URL(value);
      if (url.protocol === "http:" || url.protocol === "https:") return url.href;
    } catch {
      return "";
    }
    return "";
  }

  function openSource(link, item) {
    const url = safeUrl(item.url);
    if (url) link.href = url;
    else link.removeAttribute("href");
    link.hidden = !url;
    const kind = sourceKind(item);
    link.textContent = kind === "announcement" ? "公告 PDF ↗" :
      kind === "social" ? "微博索引 ↗" : "来源原文 ↗";
  }

  function publishedLabel(item) {
    if (!item.published_at) return "发布日期未知";
    return item.published_precision === "date" ? item.published_at.slice(0, 10) : item.published_at;
  }

  function metadata(item) {
    return [...new Set([item.publisher, item.source, item.company, item.stock_code])]
      .filter(Boolean).concat(publishedLabel(item)).join(" · ");
  }

  function scoreLabel(item) {
    const sort = $("#intel-sort").value;
    if (sort === "hot") return "热度 " + Number(item.hot_score || 0).toFixed(1);
    if (sort === "relevance") return "相关性 " + Number(item.related_score || 0);
    return "";
  }

  function setStatus(message, isError = false) {
    const status = $("#disclosure-status");
    status.textContent = message;
    status.dataset.error = String(isError);
  }

  function renderSummary(payload) {
    const summary = $("#intel-summary");
    const result = state.result;
    const count = element("strong", "", state.query || "全部标的");
    const stats = result
      ? "本次获取 " + result.fetched + " 条 · 新增 " + result.inserted + " 条 · 跳过 " + result.skipped + " 条 · 当前栏目 " + payload.total + " 条"
      : "收录 " + payload.total + " 条资讯";
    summary.replaceChildren(count, document.createTextNode("　/　" + stats));
    summary.hidden = false;
  }

  function renderFilters() {
    const sourceTabs = $("#intel-source-filters");
    for (const button of sourceTabs.querySelectorAll("button")) {
      const key = button.dataset.sourceFilter;
      button.querySelector("span").textContent = state.loaded ? String(state.counts[key] || 0) : "";
      button.setAttribute("aria-pressed", String(key === state.source));
    }

    const categorySelect = $("#intel-category-filters");
    categorySelect.replaceChildren(new Option("全部类型", "all"));
    for (const [key, label] of Object.entries(state.categories)) categorySelect.add(new Option(label, key));
    categorySelect.value = state.category;
  }

  function createReadButton(item, className, label) {
    const button = element("button", className, label);
    button.type = "button";
    button.addEventListener("click", () => openReader(item));
    return button;
  }

  function createStory(item, layout) {
    const story = element("article", "intel-card intel-story intel-story-" + layout);
    const category = element("p", "intel-story-category", item.category || "资讯");
    const heading = element(layout === "lead" ? "h2" : "h3", "intel-card-title");
    heading.append(createReadButton(item, "intel-headline", item.title));
    story.append(category, heading);

    const points = item.key_points || [];
    const excerpt = item.event_excerpt || points[0] || item.summary;
    if (excerpt) story.append(element("p", "intel-story-excerpt", excerpt));
    if (layout === "lead" && points[1]) {
      story.append(element("p", "intel-story-excerpt intel-secondary-point", points[1]));
    }

    const meta = element("p", "intel-story-meta", metadata(item));
    const score = scoreLabel(item);
    if (score) {
      const badge = element("span", "intel-story-score", score);
      badge.title = (item.hot_reasons || []).join(" · ");
      meta.append(badge);
    }
    story.append(meta);
    const context = eventContext(item);
    if (context) story.append(element("p", "intel-event-context", context));

    const actions = element("div", "intel-story-actions");
    const readLabel = sourceKind(item) === "announcement" ? "阅读公告 →" : "阅读摘要 →";
    actions.append(createReadButton(item, "intel-quiet-button", readLabel));
    const link = element("a");
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    openSource(link, item);
    actions.append(link);
    story.append(actions);
    return story;
  }

  function eventContext(item) {
    return [item.event_status, item.event_date, item.event_reason].filter(Boolean).join(" · ");
  }

  function featurePhoto() {
    const figure = element("figure", "intel-photo");
    const image = element("img");
    image.src = "./assets/market-architecture.jpg";
    image.alt = "从街面仰望城市商务区的玻璃办公楼";
    image.width = 1180;
    image.height = 787;
    image.decoding = "async";
    const caption = element("figcaption", "", "城市建筑配图 · ");
    const credit = element("a", "", "Sean Pollock / Unsplash");
    credit.href = "https://unsplash.com/photos/PhYq704ffdA";
    credit.target = "_blank";
    credit.rel = "noopener noreferrer";
    caption.append(credit);
    figure.append(image, caption);
    return figure;
  }

  function renderHotList() {
    const host = $("#intel-hot-list");
    const rows = [];
    for (const item of state.hotItems) {
      const row = element("li");
      const score = element("span", "intel-hot-score", Number(item.hot_score || 0).toFixed(1));
      score.setAttribute("aria-label", "热度 " + score.textContent);
      const content = element("div");
      content.append(
        createReadButton(item, "intel-hot-title", item.title),
        element("p", "intel-hot-meta", (item.publisher || item.hot_source || item.source) + " · " + publishedLabel(item))
      );
      row.append(score, content);
      rows.push(row);
    }
    host.replaceChildren(...rows);
    const note = $("#intel-hotnote");
    note.textContent = rows.length
      ? "实时搜索结果 · 综合匹配度、时效与来源排名"
      : "输入股票或关键词，搜索最新热点。";
  }

  function renderFeed() {
    renderFilters();
    const items = state.items;
    const feature = $("#intel-feature");
    const more = $("#intel-more");
    const list = $("#disclosures-list");
    feature.replaceChildren();
    list.replaceChildren();
    more.hidden = items.length <= 3;
    $("#intel-load-more").hidden = state.nextOffset === null;
    feature.classList.toggle("intel-single", items.length === 1);
    if (!items.length) {
      const message = state.counts.all
        ? "这个栏目暂无资讯。请切换栏目或类型。"
        : "暂无已收录资讯。输入股票代码或关键词后点击「抓取并入库」。";
      feature.append(element("p", "intel-empty", message));
      renderHotList();
      return;
    }

    const lead = createStory(items[0], "lead");
    lead.append(featurePhoto());
    feature.append(lead);

    if (items.length > 1) {
      const briefs = element("section", "intel-briefs");
      briefs.append(element("h2", "intel-section-name", "简报"));
      for (const item of items.slice(1, 3)) briefs.append(createStory(item, "brief"));
      feature.append(briefs);
    }
    list.append(...items.slice(3).map(item => createStory(item, "list")));
    renderHotList();
  }

  function updateReader(mode) {
    const item = state.reading;
    if (!item) return;
    const text = $("#intel-reader-text");
    text.textContent = (mode === "raw" ? item.raw_content : item.clean_content) || "暂无可显示的文本。";
    text.scrollTop = 0;
    for (const button of $("#intel-reader").querySelectorAll("[data-mode]")) {
      button.setAttribute("aria-pressed", String(button.dataset.mode === mode));
    }
  }

  function openReader(item) {
    state.reading = item;
    $("#intel-reader-title").textContent = item.title;
    $("#intel-reader-meta").textContent = metadata(item);
    const context = $("#intel-reader-event");
    context.textContent = eventContext(item);
    context.hidden = !context.textContent;
    const points = $("#intel-reader-points");
    points.replaceChildren(...(item.key_points || []).map(point => element("li", "", point)));
    points.hidden = !points.childElementCount;
    const source = $("#intel-reader-source");
    openSource(source, item);
    const dialog = $("#intel-reader");
    dialog.querySelector('[data-mode="raw"]').textContent =
      ({ announcement: "PDF 提取原文", social: "索引原始摘要" })[sourceKind(item)] || "来源原始文本";
    updateReader("clean");
    dialog.showModal();
    dialog.scrollTop = 0;
  }

  async function resolveApi() {
    if (activeApi) return activeApi;
    const localHost = /^(127\.0\.0\.1|localhost)$/;
    const local = localHost.test(window.location.hostname) && localHost.test(new URL(configuredApi).hostname);
    const candidates = new Set([configuredApi, ...(local ? window.OBSIDIAN_LOCAL_API_FALLBACKS || [] : [])]);
    if (window.location.hostname.endsWith(".onrender.com")) {
      try {
        const url = new URL(configuredApi);
        if (/^[a-z0-9-]+$/i.test(url.hostname)) {
          candidates.add(`${url.protocol}//${url.hostname}.onrender.com`);
        }
      } catch {
        // Keep the configured address so the normal connection error remains actionable.
      }
    }
    let reachedApi = false;
    for (const base of candidates) {
      try {
        const response = await fetch(base + "/api/intel?kind=policy&limit=1", {
          cache: "no-store",
          signal: AbortSignal.timeout(2500),
        });
        reachedApi = true;
        if (!response.ok) continue;
        const payload = await response.json();
        if (typeof payload?.counts?.policy === "number") {
          activeApi = base;
          return base;
        }
      } catch {
        continue;
      }
    }
    throw new Error(reachedApi
      ? "当前资讯后端版本较旧，请重启最新版后端后刷新页面。"
      : "无法连接资讯服务，请启动后端后重试。");
  }

  async function request(path, body) {
    const options = body ? {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    } : undefined;
    const base = await resolveApi();
    let response;
    try {
      response = await fetch(base + path, options);
    } catch (error) {
      activeApi = undefined;
      throw error;
    }
    const payload = await response.json().catch(() => null);
    if (!response.ok) {
      throw new Error(typeof payload?.detail === "string" ? payload.detail : "服务暂不可用，请稍后重试。");
    }
    if (!payload) throw new Error("资讯服务返回了无法读取的数据。");
    return payload;
  }

  async function loadSaved(query, result, source = state.source, category = "all", offset = 0) {
    const params = new URLSearchParams({
      query, sort: $("#intel-sort").value, limit: "24", kind: source, category, offset: String(offset),
    });
    const payload = await request("/api/intel?" + params);
    state.query = query;
    state.source = source;
    state.category = category;
    state.items = offset ? state.items.concat(payload.items) : payload.items;
    state.counts = payload.counts;
    state.categories = payload.categories;
    state.hotItems = payload.hot_items;
    state.nextOffset = payload.next_offset;
    state.result = result;
    state.loaded = true;
    renderSummary(payload);
    renderFeed();
  }

  async function withLoading(message, action) {
    if (state.pending) return;
    state.pending = true;
    const controls = document.querySelectorAll(
      "#disclosure-fetch, #disclosure-load, [data-hot-search], #intel-sort, #intel-category-filters, " +
      "#intel-source-filters button, #intel-load-more"
    );
    for (const control of controls) control.disabled = true;
    $("#intel-feature").setAttribute("aria-busy", "true");
    setStatus(message);
    try {
      await action();
    } catch (error) {
      setStatus(error instanceof TypeError ? "无法连接资讯服务，请稍后重试。" : error.message, true);
      if (!state.loaded) $("#intel-feature").replaceChildren(element("p", "intel-empty", "暂未载入资讯，可点击「读取已保存」重试。"));
    } finally {
      state.pending = false;
      for (const control of controls) control.disabled = false;
      $("#intel-feature").setAttribute("aria-busy", "false");
    }
  }

  function currentQuery() {
    const input = $("#disclosure-query");
    const query = input.value.trim();
    if (!query) {
      setStatus("请输入股票代码、公司名或关键词。", true);
      input.focus();
    }
    return query;
  }

  function init() {
    const now = new Date();
    const date = $("#intel-edition-date");
    date.dateTime = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Shanghai" }).format(now);
    date.textContent = new Intl.DateTimeFormat("zh-CN", {
      timeZone: "Asia/Shanghai", year: "numeric", month: "long", day: "numeric", weekday: "long",
    }).format(now);

    const sourceTabs = $("#intel-source-filters");
    for (const [key, label] of sources) {
      const button = element("button", "intel-source-filter", label);
      button.type = "button";
      button.dataset.sourceFilter = key;
      button.append(element("span", "intel-source-count"));
      button.addEventListener("click", () => {
        if (key !== state.source) refreshFeed(key, "all");
      });
      sourceTabs.append(button);
    }
    renderFilters();
    renderHotList();

    $("#disclosure-form").addEventListener("submit", event => {
      event.preventDefault();
      const query = currentQuery();
      if (!query) return;
      const selected = [...document.querySelectorAll('input[name="intel-source"]:checked')].map(input => input.value);
      if (!selected.length) {
        $(".intel-source-picker").open = true;
        setStatus("请选择至少一个抓取来源。", true);
        return;
      }
      $(".intel-source-picker").open = false;
      withLoading("正在获取所选来源的资讯…", async () => {
        const result = await request("/api/intel/fetch", { query, limit: 25, sources: selected });
        await loadSaved(query, result, "all");
        const errors = result.provider_errors || [];
        const providers = result.provider_results.map(item =>
          item.source + (item.error ? "暂不可用" : " " + item.fetched + " 条"));
        setStatus(providers.join(" · "), errors.length > 0);
      });
    });

    $("#disclosure-load").addEventListener("click", () => {
      const query = currentQuery();
      if (query) withLoading("正在读取已保存资讯…", async () => {
        await loadSaved(query, null, "all");
        setStatus("");
      });
    });

    function searchHot() {
      const query = currentQuery();
      if (query) withLoading("正在搜索实时热点…", async () => {
        const result = await request("/api/intel/hot-search", { query, limit: 25 });
        $("#intel-sort").value = "hot";
        await loadSaved(query, result, "hot");
        showSearchProvider(result);
      });
    }
    for (const button of document.querySelectorAll("[data-hot-search]")) {
      button.addEventListener("click", searchHot);
    }

    function showSearchProvider(result) {
      const provider = result?.search_provider;
      setStatus(provider ? [result.fallback_reason, "搜索来源 · " + provider].filter(Boolean).join(" · ") : "");
    }

    function refreshFeed(source, category, offset = 0) {
      withLoading("正在读取资讯…", async () => {
        await loadSaved(state.query || $("#disclosure-query").value.trim(), state.result, source, category, offset);
        showSearchProvider(state.result);
      });
    }

    $("#intel-sort").addEventListener("change", () => refreshFeed(state.source, state.category));

    $("#intel-category-filters").addEventListener("change", event => {
      refreshFeed(state.source, event.target.value);
    });
    $("#intel-load-more").addEventListener("click", () => {
      if (state.nextOffset !== null) refreshFeed(state.source, state.category, state.nextOffset);
    });

    $("#intel-reader").addEventListener("click", event => {
      const mode = event.target.closest("[data-mode]");
      if (mode) updateReader(mode.dataset.mode);
    });

    document.addEventListener("disclosures:open", () => {
      if (!state.loaded) withLoading("正在读取已保存资讯…", async () => {
        await loadSaved($("#disclosure-query").value.trim(), null);
        setStatus("");
      });
    });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
