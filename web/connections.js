/*
 * PrepperCache
 * Copyright (c) 2026 Aaron Morris / A2ThreeD.
 * Mobile connection panel for Home and the Settings dashboard.
 * SPDX-License-Identifier: MIT
 */
(() => {
  const panel = document.querySelector("[data-connections]");
  if (!panel) return;
  panel.innerHTML = `
    <div>
      <p class="connect-help" role="status">Checking local addresses…</p>
      <fieldset><legend>Choose an address for the QR code</legend></fieldset>
      <p class="connect-note"></p>
      <a href="/mobile.html">Trouble connecting? Open the mobile guide</a>
    </div>
    <figure hidden><img width="180" height="180" alt=""><figcaption></figcaption></figure>`;
  const choices = panel.querySelector("fieldset");
  const help = panel.querySelector(".connect-help");
  const note = panel.querySelector(".connect-note");
  const figure = panel.querySelector("figure");
  const image = figure.querySelector("img");
  const caption = figure.querySelector("figcaption");
  let selected = "";
  let last = "";

  function select(target) {
    selected = target.url;
    help.textContent = target.hotspot
      ? `Join “${target.hotspot}” on your phone. Stay connected if it says “No Internet,” then scan the code.`
      : "Connect your phone to the same local network as the Pi. Open the camera, scan the code and tap the link.";
    figure.hidden = true;
    if (!window.prepperCacheQR) {
      help.textContent += " QR code unavailable. Type the selected address into your browser.";
      return;
    }
    const svg = window.prepperCacheQR(selected, { ecc: "M", border: 4 });
    image.src = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(svg);
    image.alt = `QR code for ${selected}`;
    caption.textContent = selected;
    figure.hidden = false;
  }

  function render(info, locked) {
    const key = JSON.stringify([info, locked]);
    if (key === last) return;
    last = key;
    const targets = [];
    const notes = [];
    if (info) {
      for (const lan of info.lan) {
        targets.push({ label: `Local network · ${lan.interface}`, url: `http://${lan.address}/` });
      }
      if (!info.lan.length) notes.push("No active local IPv4 address detected.");
      const ap = info.hotspot;
      if (ap.address) {
        targets.push({ label: `Hotspot · ${ap.ssid}`, hotspot: ap.ssid, url: `http://${ap.address}/` });
      } else {
        notes.push(`Hotspot · ${ap.enabled ? "Not running" : "Off"} (configured address ${ap.configured})`);
      }
      if (info.hostname) targets.push({ label: "Hostname", url: `http://${info.hostname}/` });
    } else {
      notes.push(locked ? "Sign in to Settings for the Pi’s other addresses." : "Unable to check the Pi’s network addresses.");
      if (!["localhost", "127.0.0.1", "[::1]"].includes(location.hostname)) {
        targets.push({ label: "Current portal", url: location.origin + "/" });
      }
    }
    note.textContent = notes.join(" ");
    choices.querySelectorAll("label").forEach(label => label.remove());
    choices.hidden = !targets.length;
    if (!targets.length) {
      help.textContent = "No shareable address available. Check the Pi’s network connection.";
      figure.hidden = true;
      return;
    }
    const active = targets.find(item => item.url === selected)
      || targets.find(item => item.url === location.origin + "/" && item.label !== "Hostname")
      || targets[0];
    for (const target of targets) {
      const label = document.createElement("label");
      const radio = document.createElement("input");
      radio.type = "radio";
      radio.name = "connection-address";
      radio.checked = target === active;
      radio.onchange = () => select(target);
      const text = document.createElement("span");
      const address = document.createElement("strong");
      address.textContent = target.url;
      text.append(target.label, address);
      label.append(radio, text);
      choices.append(label);
    }
    select(active);
  }

  let request;
  async function refresh() {
    if (document.hidden || !panel.getClientRects().length) {
      request?.abort();
      choices.querySelectorAll("label").forEach(label => label.remove());
      figure.hidden = true;
      image.removeAttribute("src");
      image.alt = caption.textContent = note.textContent = "";
      help.textContent = "Checking local addresses…";
      last = "";
      return;
    }
    if (request) return;
    request = new AbortController();
    const timer = setTimeout(() => request.abort(), 8000);
    try {
      const response = await fetch("/api/connections", { cache: "no-store", signal: request.signal });
      render(response.ok ? await response.json() : null, response.status === 401);
    } catch {
      if (!document.hidden && panel.getClientRects().length) render(null, false);
    } finally {
      clearTimeout(timer);
      request = null;
    }
  }
  const observer = new MutationObserver(refresh);
  for (let node = panel.parentElement; node && node !== document.body; node = node.parentElement) {
    observer.observe(node, { attributes: true, attributeFilter: ["class", "open"] });
  }
  document.addEventListener("visibilitychange", refresh);
  window.addEventListener("pageshow", refresh);
  setInterval(refresh, 30000);
  refresh();
})();
