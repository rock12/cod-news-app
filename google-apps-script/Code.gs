/**
 * Google Apps Script — бесплатный сборщик и переводчик новостей Call of Duty.
 * Работает на серверах Google (до 90 минут/день бесплатно, без лимитов GitHub Actions).
 *
 * Настройка (Script Properties / Свойства скрипта):
 * - DEEPSEEK_API_KEY (необязательно): ключ DeepSeek для игрового перевода; без него используется LanguageApp.
 * - GITHUB_TOKEN (необязательно): Personal Access Token с правами repo/contents для автообновления docs/news.json в GitHub.
 * - GITHUB_REPO: "rock12/cod-news-app"
 */

var TWITTER_ACCOUNTS = [
  { handle: "CallofDuty", isOfficial: true, isLeak: false },
  { handle: "CODUpdates", isOfficial: true, isLeak: false },
  { handle: "Treyarch", isOfficial: true, isLeak: false },
  { handle: "RavenSoftware", isOfficial: true, isLeak: false },
  { handle: "InfinityWard", isOfficial: true, isLeak: false },
  { handle: "SHGames", isOfficial: true, isLeak: false },
  { handle: "charlieINTEL", isOfficial: false, isLeak: false },
  { handle: "ModernWarzone", isOfficial: false, isLeak: false },
  { handle: "DETONATEDcom", isOfficial: false, isLeak: false },
  { handle: "WarzoneUpdates", isOfficial: false, isLeak: false },
  { handle: "TheGhostOfHope", isOfficial: false, isLeak: true },
  { handle: "BobNetworkUK", isOfficial: false, isLeak: true },
  { handle: "HeyImAlaix", isOfficial: false, isLeak: true },
  { handle: "RealitysUK", isOfficial: false, isLeak: true },
  { handle: "TheMW2Ghost", isOfficial: false, isLeak: true },
  { handle: "WZStatsGG", isOfficial: false, isLeak: false },
  { handle: "TrueGameData", isOfficial: false, isLeak: false },
  { handle: "CODMunityGG", isOfficial: false, isLeak: false }
];

var RSS_FEEDS = [
  { name: "CharlieINTEL (Сайт)", url: "https://www.charlieintel.com/feed/", category: "community" },
  { name: "Dexerto CoD", url: "https://www.dexerto.com/call-of-duty/feed/", category: "community" },
  { name: "Dot Esports CoD", url: "https://dotesports.com/call-of-duty/feed", category: "community" }
];

var LEAK_KEYWORDS = ["leak", "datamine", "datamined", "rumor", "rumour", "unreleased", "game files", "insider"];

function updateCodNews() {
  var props = PropertiesService.getScriptProperties();
  var cachedRaw = props.getProperty("NEWS_JSON");
  var existingMap = {};

  if (cachedRaw) {
    try {
      var parsed = JSON.parse(cachedRaw);
      (parsed.items || []).forEach(function (it) {
        if (it && it.id) existingMap[it.id] = it;
      });
    } catch (e) {}
  }

  var fetched = [];
  fetched = fetched.concat(fetchCodBlog_());
  fetched = fetched.concat(fetchAllRss_());
  fetched = fetched.concat(fetchAllTwitter_());

  var newCount = 0;
  var deepseekKey = (props.getProperty("DEEPSEEK_API_KEY") || "").trim();

  fetched.forEach(function (item) {
    if (!item.is_official && !item.is_leak) {
      var low = (item.original_title + " " + item.original_text).toLowerCase();
      for (var i = 0; i < LEAK_KEYWORDS.length; i++) {
        if (low.indexOf(LEAK_KEYWORDS[i]) !== -1) {
          item.is_leak = true;
          break;
        }
      }
    }
    if (existingMap[item.id] && existingMap[item.id].title_ru) {
      return;
    }
    var tr = translateToRussian_(item.original_title, item.original_text, deepseekKey);
    item.title_ru = tr.title_ru;
    item.text_ru = tr.text_ru;
    existingMap[item.id] = item;
    newCount++;
  });

  var allItems = Object.keys(existingMap).map(function (k) { return existingMap[k]; });
  allItems.sort(function (a, b) {
    return (b.published_at || b.fetched_at || "").localeCompare(a.published_at || a.fetched_at || "");
  });
  var finalItems = allItems.slice(0, 200);

  var payload = {
    updated_at: new Date().toISOString(),
    total: finalItems.length,
    items: finalItems
  };
  var jsonStr = JSON.stringify(payload, null, 2);
  props.setProperty("NEWS_JSON", jsonStr);

  // Если задан GITHUB_TOKEN, обновляем docs/news.json в репозитории для GitHub Pages
  var ghToken = (props.getProperty("GITHUB_TOKEN") || "").trim();
  var ghRepo = (props.getProperty("GITHUB_REPO") || "rock12/cod-news-app").trim();
  if (ghToken && newCount > 0) {
    pushToGitHub_(ghRepo, "docs/news.json", jsonStr, ghToken);
  }

  Logger.log("Готово: всего " + finalItems.length + ", новых " + newCount);
}

/**
 * Веб-эндпоинт: можно использовать URL скрипта напрямую вместо GitHub Pages.
 */
function doGet() {
  var jsonStr = PropertiesService.getScriptProperties().getProperty("NEWS_JSON") || '{"updated_at":"","total":0,"items":[]}';
  return ContentService.createTextOutput(jsonStr).setMimeType(ContentService.MimeType.JSON);
}

function fetchCodBlog_() {
  var items = [];
  var url = "https://www.callofduty.com/content/atvi/callofduty/blog/web/en/home/jcr:content/root/responsivegrid/blog_feed.feed.json";
  try {
    var resp = UrlFetchApp.fetch(url, { muteHttpExceptions: true });
    if (resp.getResponseCode() !== 200) return items;
    var data = JSON.parse(resp.getContentText());
    var list = Array.isArray(data) ? data : (data.articles || data.items || []);
    list.slice(0, 15).forEach(function (art) {
      var title = cleanText_(art.title || art.headline || "", 220);
      if (!title) return;
      var link = art.url || art.link || "";
      if (link.indexOf("http") !== 0) link = "https://www.callofduty.com" + link;
      var summary = cleanText_(art.summary || art.description || title, 1000);
      var img = typeof art.image === "string" ? art.image : (art.image && art.image.url ? art.image.url : null);
      if (img && img.indexOf("/") === 0) img = "https://www.callofduty.com" + img;
      items.push({
        id: makeId_(link || title),
        source_name: "Call of Duty Blog",
        source_type: "official_site",
        is_official: true,
        is_leak: false,
        url: link,
        original_title: title,
        original_text: summary,
        title_ru: "",
        text_ru: "",
        image_url: img,
        published_at: toIso_(art.publishDate || art.date),
        fetched_at: new Date().toISOString()
      });
    });
  } catch (e) {}
  return items;
}

function fetchAllRss_() {
  var items = [];
  RSS_FEEDS.forEach(function (feed) {
    try {
      var resp = UrlFetchApp.fetch(feed.url, { muteHttpExceptions: true });
      if (resp.getResponseCode() !== 200) return;
      var doc = XmlService.parse(resp.getContentText());
      var root = doc.getRootElement();
      var channel = root.getChild("channel");
      if (!channel) return;
      var entries = channel.getChildren("item").slice(0, 15);
      entries.forEach(function (entry) {
        var title = cleanText_(entry.getChildText("title") || "", 220);
        var link = (entry.getChildText("link") || "").trim();
        if (!title || !link) return;
        var desc = cleanText_(stripHtml_(entry.getChildText("description") || title), 1000);
        var pub = toIso_(entry.getChildText("pubDate"));
        items.push({
          id: makeId_(link),
          source_name: feed.name,
          source_type: feed.category,
          is_official: false,
          is_leak: false,
          url: link,
          original_title: title,
          original_text: desc || title,
          title_ru: "",
          text_ru: "",
          image_url: null,
          published_at: pub,
          fetched_at: new Date().toISOString()
        });
      });
    } catch (e) {}
  });
  return items;
}

function fetchAllTwitter_() {
  var items = [];
  TWITTER_ACCOUNTS.forEach(function (acc) {
    var url = "https://syndication.twitter.com/srv/timeline-profile/screen-name/" + acc.handle;
    try {
      var resp = UrlFetchApp.fetch(url, {
        muteHttpExceptions: true,
        headers: { "User-Agent": "Mozilla/5.0" }
      });
      if (resp.getResponseCode() !== 200) return;
      var html = resp.getContentText();
      var match = html.match(/id="__NEXT_DATA__"[^>]*>([\s\S]*?)<\/script>/);
      if (!match) return;
      var json = JSON.parse(match[1]);
      var entries = (((json.props || {}).pageProps || {}).timeline || {}).entries || [];
      entries.slice(0, 15).forEach(function (entry) {
        if (entry.type !== "tweet") return;
        var tweet = (entry.content || {}).tweet || {};
        var target = tweet.retweeted_status || tweet;
        var tweetId = tweet.id_str || target.id_str;
        var text = cleanText_((target.full_text || target.text || "").replace(/https:\/\/t\.co\/\S+/g, ""), 1000);
        if (!text || !tweetId) return;
        if (text.charAt(0) === "@" && text.toLowerCase().indexOf("@" + acc.handle.toLowerCase()) !== 0) return;
        var tweetUrl = "https://x.com/" + acc.handle + "/status/" + tweetId;
        var media = ((target.entities || {}).media || [])[0];
        var img = media ? (media.media_url_https || media.media_url || null) : null;
        items.push({
          id: makeId_(tweetUrl),
          source_name: "@" + acc.handle,
          source_type: "twitter",
          is_official: acc.isOfficial,
          is_leak: acc.isLeak,
          url: tweetUrl,
          original_title: text.length > 110 ? text.slice(0, 107) + "..." : text,
          original_text: text,
          title_ru: "",
          text_ru: "",
          image_url: img,
          published_at: toIso_(tweet.created_at || target.created_at),
          fetched_at: new Date().toISOString()
        });
      });
    } catch (e) {}
  });
  return items;
}

function translateToRussian_(title, body, deepseekKey) {
  if (!title && !body) return { title_ru: "", text_ru: "" };
  if (deepseekKey) {
    try {
      var resp = UrlFetchApp.fetch("https://api.deepseek.com/chat/completions", {
        method: "post",
        contentType: "application/json",
        headers: { Authorization: "Bearer " + deepseekKey },
        muteHttpExceptions: true,
        payload: JSON.stringify({
          model: "deepseek-chat",
          messages: [
            { role: "system", content: "Ты игровой переводчик новостей Call of Duty. Отвечай только валидным JSON." },
            {
              role: "user",
              content:
                'Переведи на естественный русский язык. Верни строго JSON {"title_ru":"...","text_ru":"..."}.\nЗаголовок: ' +
                title.slice(0, 500) +
                "\nТекст: " +
                body.slice(0, 4000)
            }
          ],
          response_format: { type: "json_object" },
          temperature: 0.2
        })
      });
      if (resp.getResponseCode() === 200) {
        var out = JSON.parse(resp.getContentText());
        var parsed = JSON.parse(out.choices[0].message.content);
        if (parsed.title_ru) {
          return {
            title_ru: String(parsed.title_ru).trim(),
            text_ru: String(parsed.text_ru || parsed.title_ru).trim()
          };
        }
      }
    } catch (e) {}
  }

  try {
    var titleRu = title ? LanguageApp.translate(title.slice(0, 500), "en", "ru") : "";
    var textRu = body === title ? titleRu : (body ? LanguageApp.translate(body.slice(0, 4500), "en", "ru") : "");
    return { title_ru: titleRu || title, text_ru: textRu || body };
  } catch (e) {
    return { title_ru: title, text_ru: body };
  }
}

function pushToGitHub_(repo, path, content, token) {
  var apiUrl = "https://api.github.com/repos/" + repo + "/contents/" + path;
  var sha = null;
  var getResp = UrlFetchApp.fetch(apiUrl, {
    muteHttpExceptions: true,
    headers: { Authorization: "Bearer " + token, Accept: "application/vnd.github+json" }
  });
  if (getResp.getResponseCode() === 200) {
    sha = JSON.parse(getResp.getContentText()).sha;
  }
  var body = {
    message: "chore: update CoD news via Google Apps Script",
    content: Utilities.base64Encode(content, Utilities.Charset.UTF_8)
  };
  if (sha) body.sha = sha;
  UrlFetchApp.fetch(apiUrl, {
    method: "put",
    contentType: "application/json",
    headers: { Authorization: "Bearer " + token, Accept: "application/vnd.github+json" },
    muteHttpExceptions: true,
    payload: JSON.stringify(body)
  });
}

function makeId_(raw) {
  var digest = Utilities.computeDigest(Utilities.DigestAlgorithm.SHA_256, raw, Utilities.Charset.UTF_8);
  return digest.map(function (b) { return ("0" + (b & 0xff).toString(16)).slice(-2); }).join("").slice(0, 16);
}

function cleanText_(text, maxLen) {
  var s = String(text || "").replace(/\s+/g, " ").trim();
  return s.length > maxLen ? s.slice(0, maxLen - 3).trim() + "..." : s;
}

function stripHtml_(html) {
  return String(html || "").replace(/<[^>]+>/g, " ");
}

function toIso_(raw) {
  if (!raw) return new Date().toISOString();
  var d = new Date(raw);
  return isNaN(d.getTime()) ? new Date().toISOString() : d.toISOString();
}
