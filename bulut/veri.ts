// "veri" işlevi (Supabase Edge Function, G-983): giriş yapmış kişiye gizli veri deposundan süreli indirme bağlantısı verir.
// Kurulum: KURULUM.md. Depo anahtarı sadece burada, VERI_DEPOSU_ANAHTARI gizli değerinde durur; hiçbir cevaba girmez.
// Tür yazılmaz: aynı dosyayı testler Node ile çalıştırır.

const REPO = "https://api.github.com/repos/yagiz-demir1/vela-veri/";
const LISTING = "releases/tags/veri-paketi";
const ASSET = /^releases\/assets\/\d+$/;
let pack = new Set(); // veri paketinin son görülen dosyaları; listede olmayan sorulunca liste yenilenir
const FILES = new Set([
  "contents/haberler.csv?ref=kayit/haberler",
  "contents/bist-finansallar.json?ref=kayit/finansallar",
  "contents/haber-olay-ozet.json?ref=kayit/haber-olaylari",
  "contents/haber-olaylari-son.csv?ref=kayit/haber-olaylari",
  "contents/haber-olaylari.csv?ref=kayit/haber-olaylari",
]);

const answer = (status, body) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json", "Cache-Control": "no-store" } });

/** Jetonu hesap sunucusuna sorar: silinmiş ya da kapatılmış hesap da burada elenir. */
async function signedIn(request) {
  const token = request.headers.get("Authorization") ?? "";
  if (!token.startsWith("Bearer ")) return false;
  const reply = await fetch(`${Deno.env.get("SUPABASE_URL")}/auth/v1/user`, {
    headers: { Authorization: token, apikey: request.headers.get("apikey") ?? "" },
  });
  return reply.ok && Boolean((await reply.json()).id);
}

const github = (path, key) => fetch(REPO + path, {
  redirect: "manual", // sürüm eki süreli bir adrese yönlenir: dosya buradan geçmez, adresi verilir
  headers: {
    Authorization: `Bearer ${key}`,
    Accept: ASSET.test(path) ? "application/octet-stream" : "application/vnd.github.object+json",
    "X-GitHub-Api-Version": "2022-11-28",
    "User-Agent": "vela",
  },
});

async function assets(listing) {
  const list = (await listing.json()).assets.map(({ name, url }) => ({ name, url }));
  pack = new Set(list.map(({ url }) => url.replace(REPO, "")));
  return list;
}

function failure(reply) {
  // GitHub istek sınırını da 403 ile bildirir: geçerli anahtar boşuna yenilenmesin.
  const limited = reply.status === 429 || (reply.status === 403
    && (reply.headers.get("x-ratelimit-remaining") === "0" || reply.headers.has("retry-after")));
  if (limited) return answer(429, { code: "yogun" });
  if (reply.status === 404) return answer(404, { code: "dosya_yok" });
  if (reply.status === 401 || reply.status === 403) return answer(424, { code: "anahtar_gecersiz" });
  return answer(502, { code: "depo" });
}

async function handle(request) {
  if (request.method !== "POST") return answer(405, { code: "yontem" });
  if (!(await signedIn(request))) return answer(401, { code: "giris_yok" });
  const { yol } = await request.json().catch(() => ({}));
  const asset = typeof yol === "string" && ASSET.test(yol);
  if (!asset && yol !== LISTING && !FILES.has(yol)) return answer(403, { code: "izin_yok" });
  const key = Deno.env.get("VERI_DEPOSU_ANAHTARI");
  if (!key) return answer(424, { code: "anahtar_yok" });

  if (asset && !pack.has(yol)) {
    const listing = await github(LISTING, key);
    if (!listing.ok) return failure(listing);
    await assets(listing);
    if (!pack.has(yol)) return answer(403, { code: "izin_yok" });
  }
  const reply = await github(yol, key);
  if (asset && reply.status === 302) return answer(200, { adres: reply.headers.get("Location") });
  if (asset || !reply.ok) return failure(reply);
  if (yol === LISTING) return answer(200, { assets: await assets(reply) });
  return answer(200, { adres: (await reply.json()).download_url });
}

Deno.serve((request) => handle(request).catch(() => answer(502, { code: "depo" })));
