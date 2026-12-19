// Draws a stored fuel plan: the route, start and finish, and numbered fuel stops.
(function () {
  "use strict";
  var plan = JSON.parse(document.getElementById("plan-data").textContent);

  function escape(text) {
    var div = document.createElement("div");
    div.textContent = String(text);
    return div.innerHTML;
  }

  function money(value) {
    return "$" + Number(value).toFixed(2);
  }

  function pin(text, extraClass) {
    return L.divIcon({
      className: "",
      html: '<div class="pin ' + extraClass + '">' + escape(text) + "</div>",
      iconSize: [28, 28],
      iconAnchor: [14, 14],
      popupAnchor: [0, -14],
    });
  }

  var map = L.map("map", { zoomControl: true });
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19,
    attribution:
      '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
  }).addTo(map);
  map.attributionControl.addAttribution(plan.attribution.map(escape).join(" | "));

  var features = plan.geojson.features;
  var routeFeature = features.find(function (f) { return f.properties.role === "route"; });
  var line = L.geoJSON(routeFeature, { style: { color: "#1d4ed8", weight: 5, opacity: 0.8 } }).addTo(map);
  map.fitBounds(line.getBounds(), { padding: [30, 30] });

  [["start", "A", plan.start], ["finish", "B", plan.finish]].forEach(function (end) {
    L.marker([end[2].lat, end[2].lon], { icon: pin(end[1], end[0]), title: end[2].label })
      .bindPopup("<strong>" + (end[0] === "start" ? "Start" : "Finish") + "</strong><br>" + escape(end[2].label))
      .addTo(map);
  });

  var markers = {};
  plan.fuel_stops.forEach(function (stop) {
    var popup =
      "<strong>" + stop.sequence + ". " + escape(stop.name) + "</strong><br>" +
      escape(stop.address) + ", " + escape(stop.city) + ", " + escape(stop.state) + "<br>" +
      "$" + stop.price_per_gallon.toFixed(3) + " per gallon<br>" +
      "Buy " + stop.gallons.toFixed(1) + " gal for " + money(stop.cost_usd) + "<br>" +
      "Route mile " + stop.route_mile.toFixed(0) + ", " + stop.off_route_miles.toFixed(1) + " mi off the route";
    markers[stop.sequence] = L.marker([stop.lat, stop.lon], {
      icon: pin(stop.sequence, ""),
      title: stop.name,
      zIndexOffset: 1000,
    }).bindPopup(popup).addTo(map);
  });

  var list = document.getElementById("stops");
  if (list) {
    list.addEventListener("click", focusStop);
    list.addEventListener("keydown", function (event) {
      if (event.key === "Enter") { focusStop(event); }
    });
  }

  function focusStop(event) {
    var item = event.target.closest("li[data-sequence]");
    if (!item) { return; }
    var marker = markers[item.getAttribute("data-sequence")];
    map.setView(marker.getLatLng(), Math.max(map.getZoom(), 9));
    marker.openPopup();
  }
})();
