// Test E2E du scénario de démonstration. Prérequis : API sur :8000, front (vite) sur :5173.
// Usage : node e2e/demo.cjs <image_troupeau.jpg>
const { chromium } = require("playwright");
const assert = require("assert");
const IMG = process.argv[2];
const URL = process.env.WEB_URL || "http://localhost:5173";

(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage();
  const errors = [];
  page.on("pageerror", e => errors.push(e.message));
  const step = s => console.log("✓", s);
  await page.goto(URL);

  // Compte
  const u = "e2e" + Date.now();
  const reg = page.locator("form").nth(1);
  await reg.locator("[name=username]").fill(u);
  await reg.locator("[name=password]").fill("pw-e2e-123");
  await reg.locator("button").click();
  await page.waitForSelector("text=Nouvelle exploitation");
  step("inscription / connexion");

  // Exploitation
  for (const [k, v] of Object.entries({ name: "Ferme Kasapa", owner: "M. Ilunga", lat: "-11.66", lon: "27.48", area_ha: "120" }))
    await page.fill(`[name=${k}]`, v);
  await page.locator("button:text-is(\"Créer\")").first().click();
  await page.waitForSelector("#farm option:has-text('Ferme Kasapa')", { state: "attached" });
  step("exploitation créée");

  // Registre
  await page.click("nav >> text=Registre");
  for (const t of ["B-001", "B-002"]) {
    await page.fill("[name=tag]", t); await page.fill("[name=sex]", "F"); await page.click("button:text-is(\"Ajouter\")");
    await page.waitForSelector(`#cows >> text=${t}`);
  }
  step("2 bovins enregistrés");

  // Mission + import + analyse
  await page.click("nav >> text=Missions");
  await page.locator("[name=name]:visible").fill("Recensement décembre"); await page.fill("[name=type]", "audit");
  await page.locator("button:text-is(\"Créer\")").last().click();
  await page.waitForSelector("text=Mission : Recensement décembre");
  await page.setInputFiles("#media", IMG);
  await page.waitForSelector("text=1 média(s)");
  step("mission créée, photo importée");
  const csv = require("path").join(require("os").tmpdir(), "telemetry.csv");
  require("fs").writeFileSync(csv, `file,lat,lon,altitude,yaw,pitch\n${require("path").basename(IMG)},-11.66,27.48,40,0,-90\n`);
  await page.locator("input[accept='.csv']").setInputFiles(csv);
  await page.waitForSelector("text=Télémétrie appliquée à 1 média(s)");
  step("télémétrie GPS importée");
  await page.click("#analyze");
  await page.waitForSelector("#summary", { timeout: 120000 });
  await page.waitForFunction(() => !document.querySelector("#analyze")?.textContent?.includes("cours"), null, { timeout: 120000 });
  const summary = await page.textContent("#summary");
  const detected = +summary.match(/Détectés: (\d+)/)[1];
  assert(detected >= 4, "détections attendues ≥ 4, obtenu : " + summary);
  assert(await page.isVisible("text=statut : terminee"));
  assert(await page.isVisible("text=B-001 : non observé pendant cette mission — à vérifier"));
  step(`analyse terminée : ${summary}`);

  // Validation manuelle d'une identification
  await page.locator("table select").first().selectOption({ label: "B-001" });
  await page.waitForFunction(() => /Identifiés: 1/.test(document.querySelector("#summary").textContent));
  assert(await page.isVisible("text=Non observés pendant cette mission (à vérifier) : B-002"));
  step("identification validée, audit mis à jour");

  // Rapport exporté
  const [popup] = await Promise.all([page.waitForEvent("popup"), page.click("text=Exporter le rapport")]);
  await popup.waitForSelector("text=Rapport d'inspection");
  assert(await popup.isVisible("text=Ferme Kasapa"));
  await popup.close();
  step("rapport exporté");

  // Tableau de bord, carte, historique
  await page.click("nav >> text=Tableau de bord");
  assert(/Bovins enregistrés: 2 \| Missions: 1/.test(await page.textContent("#kpi")));
  await page.click("nav >> text=Carte");
  await page.waitForSelector(".leaflet-container");
  const markers = await page.locator("path.leaflet-interactive").count();
  assert(markers >= detected, "marqueurs sur la carte : " + markers);
  step(`carte : ${markers} tracés (bovins + détections + couverture)`);
  await page.click("nav >> text=Registre");
  await page.locator("#cows tr", { hasText: "B-001" }).locator("text=Historique").click();
  await page.waitForSelector("text=Historique de B-001");
  assert(await page.isVisible("li:has-text('(estimee)')"));
  assert(await page.isVisible("#cows >> text=identifie"));
  step("historique du bovin");

  await page.screenshot({ path: process.env.SHOT || "e2e/registre.png", fullPage: true });
  assert.deepStrictEqual(errors, [], "erreurs JS : " + errors);
  await browser.close();
  console.log("E2E OK");
})().catch(e => { console.error("E2E ÉCHEC :", e.message); process.exit(1); });
