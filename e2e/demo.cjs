// Test E2E du parcours éleveur complet. Prérequis : API sur :8000, front (vite) sur :5173.
// Usage : node e2e/demo.cjs <image_troupeau.jpg>
const { chromium } = require("playwright");
const assert = require("assert");
const fs = require("fs");
const os = require("os");
const path = require("path");

const IMG = process.argv[2];
const URL = process.env.WEB_URL || "http://localhost:5173";

(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1400, height: 1000 } });
  const errors = [];
  page.on("pageerror", e => errors.push(e.message));
  const step = s => console.log("✓", s);
  const nav = to => page.click(`nav >> a[href='${to}']`);
  const tile = async label => +(await page.textContent(`#summary [aria-label="${label}"] .text-2xl`)).match(/\d+/)[0];

  // 1. Compte
  await page.goto(URL + "/login");
  await page.click("text=Créer un compte");
  await page.fill("[name=username]", "e2e" + Date.now());
  await page.fill("[name=password]", "pw-e2e-123");
  await page.click("button:text-is('Créer mon compte')");
  await page.waitForSelector("text=Créer l'exploitation");
  step("inscription → redirigé vers la création d'exploitation");

  // 2. Exploitation
  for (const [k, v] of Object.entries({ name: "Ferme Kasapa", owner: "M. Ilunga", lat: "-11.66", lon: "27.48", area_ha: "120" }))
    await page.fill(`[name=${k}]`, v);
  await page.click("button:text-is(\"Créer l'exploitation\")");
  await page.waitForSelector("text=Bovins actifs");
  step("exploitation créée, tableau de bord affiché");

  // 3. Registre : âge → catégorie et UBT calculés
  await nav("/registre");
  for (const t of ["B-001", "B-002"]) {
    await page.fill("[name=tag]", t);
    await page.selectOption("[name=sex]", "F");
    await page.fill("[name=age_years]", "4");
    await page.click("button:text-is('Ajouter')");
    await page.waitForSelector(`#cows >> text=${t}`);
  }
  assert(await page.isVisible("#cows tr:has-text('B-001') >> text=Vache"), "catégorie calculée");
  step("2 bovins enregistrés (catégorie « Vache » déduite)");

  // 4. Mission : création, import, télémétrie, analyse
  await nav("/missions");
  await page.fill("[name=name]", "Recensement décembre");
  await page.click("button:text-is('Créer et importer les médias')");
  await page.waitForSelector("h1:text-is('Recensement décembre')");
  await page.locator("input[type=file][multiple]").setInputFiles(IMG);
  await page.waitForSelector("text=Analyser 1 média(s)");
  const csv = path.join(os.tmpdir(), "telemetry.csv");
  fs.writeFileSync(csv, `file,lat,lon,altitude,yaw,pitch\n${path.basename(IMG)},-11.66,27.48,40,0,-90\n`);
  await page.locator("input[accept='.csv']").setInputFiles(csv);
  await page.waitForSelector("text=Télémétrie appliquée à 1 média(s)");
  step("mission créée, photo et télémétrie importées");
  await page.click("#analyze");
  await page.waitForSelector("#summary", { timeout: 180000 });
  const detected = await tile("Détectés");
  assert(detected >= 4, "détections attendues ≥ 4, obtenu : " + detected);
  assert(await page.isVisible("li:has-text('B-001')"), "B-001 non observé → à vérifier");
  step(`analyse IA : ${detected} animaux détectés`);
  await page.waitForSelector("img.leaflet-image-layer");
  step("photo numérisée sur la carte du vol (orthophoto + emprise)");

  // 5. Validation d'une identité → audit recalculé
  await page.locator("select[aria-label=Bovin]").first().selectOption({ label: "B-001" });
  await page.waitForFunction(() => !/B-001/.test([...document.querySelectorAll("li")].map(l => l.textContent).join()));
  assert.strictEqual(await tile("Identifiés"), 1);
  step("identification validée, audit mis à jour");

  // 6. Certificat + vérification publique
  await page.click("button:text-is(\"Certifier l'audit\")");
  await page.click("text=Page de vérification publique");
  await page.waitForSelector("text=Certificat authentique");
  assert(await page.isVisible("text=Données inchangées depuis l'émission"));
  step("certificat émis et vérifié publiquement");
  await page.goBack();
  await page.waitForSelector("#summary");

  // 7. Rapport imprimable
  const [popup] = await Promise.all([page.waitForEvent("popup"), page.click("text=Exporter le rapport")]);
  await popup.waitForSelector("text=Ferme Kasapa");
  await popup.close();
  step("rapport exporté");

  // 8. Tableau de bord, carte, historique
  await nav("/");
  await page.waitForSelector("#alerts li");
  const open = await page.locator("#alerts li").count();
  await page.locator("#alerts li").first().locator("text=Marquer comme traitée").click();
  await page.waitForFunction(n => document.querySelectorAll("#alerts li").length === n - 1, open);
  step(`tableau de bord : alerte traitée (${open} → ${open - 1})`);
  await nav("/carte");
  await page.waitForSelector(".leaflet-container img.leaflet-image-layer");
  assert(/Recensement décembre/.test(await page.textContent("#ortho")), "orthophoto proposée en fond de carte");
  const marks = await page.locator("path.leaflet-interactive").count();
  assert(marks >= detected, "tracés sur la carte : " + marks);
  step(`carte : ${marks} tracés`);
  await nav("/registre");
  await page.locator("#cows tr", { hasText: "B-001" }).locator("text=Historique").click();
  await page.waitForSelector("text=Historique de B-001");
  step("historique du bovin");

  await page.screenshot({ path: process.env.SHOT || "e2e/registre.png", fullPage: true });
  assert.deepStrictEqual(errors, [], "erreurs JS : " + errors);
  await browser.close();
  console.log("E2E OK");
})().catch(e => { console.error("E2E ÉCHEC :", e.message); process.exit(1); });
