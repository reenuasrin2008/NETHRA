import { useEffect, useRef, useState } from 'react';
import maplibregl from 'maplibre-gl';
import 'maplibre-gl/dist/maplibre-gl.css';
import type { AllocationRecord, DetectionRecord, ZoneRecord } from '../types/api';

interface OpsMapProps {
  zones: ZoneRecord[];
  selectedZoneId: string | null;
  river: GeoJSON.FeatureCollection | null;
  flood: GeoJSON.FeatureCollection | null;
  roads: GeoJSON.FeatureCollection | null;
  routes: GeoJSON.FeatureCollection | null;
  facilities: GeoJSON.FeatureCollection | null;
  allocations: AllocationRecord[];
  detections: DetectionRecord[];
  selectedDetection: DetectionRecord | null;
  onSelectDetection: (det: DetectionRecord) => void;
}

function makeCirclePolygon(lon: number, lat: number, radiusM: number, steps = 36): GeoJSON.FeatureCollection {
  const coords: number[][] = [];
  const dLat = radiusM / 111320;
  const dLon = radiusM / (111320 * Math.cos((lat * Math.PI) / 180));
  for (let i = 0; i <= steps; i++) {
    const a = (i / steps) * 2 * Math.PI;
    coords.push([lon + dLon * Math.cos(a), lat + dLat * Math.sin(a)]);
  }
  return {
    type: 'FeatureCollection',
    features: [{ type: 'Feature', geometry: { type: 'Polygon', coordinates: [coords] }, properties: {} }],
  };
}

export function OpsMap({
  zones,
  selectedZoneId,
  river,
  flood,
  roads,
  routes,
  facilities,
  allocations,
  detections,
  selectedDetection,
  onSelectDetection,
}: OpsMapProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const detsRef = useRef<DetectionRecord[]>(detections);
  detsRef.current = detections;

  const [mapReady, setMapReady] = useState(false);
  const [mapError, setMapError] = useState<string | null>(null);
  const [cursorCoord, setCursorCoord] = useState<string>('26.14450, 91.73620');
  const [layers, setLayers] = useState({
    river: true,
    flood: true,
    zones: true,
    roads: true,
    routes: true,
    facilities: true,
    teams: true,
    detections: true,
    raster: true,
  });

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;
    let map: maplibregl.Map;
    try {
      map = new maplibregl.Map({
        container: containerRef.current,
        style: {
          version: 8,
          sources: {
            rasterProxy: {
              type: 'raster',
              tiles: ['/api/tiles/{z}/{x}/{y}'],
              tileSize: 256,
            },
          },
          layers: [
            { id: 'bg', type: 'background', paint: { 'background-color': '#0B0E12' } },
            { id: 'raster-base', type: 'raster', source: 'rasterProxy', layout: { visibility: 'visible' }, paint: { 'raster-opacity': 0.42 } },
          ],
        },
        center: [91.7362, 26.1445],
        zoom: 12.1,
      });
    } catch (err) {
      setMapError(`WebGL/MapLibre init failed: ${(err as Error).message}`);
      return;
    }

    map.addControl(new maplibregl.NavigationControl({ showCompass: true }), 'top-right');
    mapRef.current = map;

    const ro = new ResizeObserver(() => map.resize());
    ro.observe(containerRef.current);

    map.on('mousemove', (e) => {
      setCursorCoord(`${e.lngLat.lat.toFixed(5)}, ${e.lngLat.lng.toFixed(5)}`);
    });

    map.on('load', () => {
      const empty: GeoJSON.FeatureCollection = { type: 'FeatureCollection', features: [] };
      for (const id of ['river', 'zones', 'selected-zone', 'flood', 'roads', 'routes', 'facilities', 'teams', 'detections', 'uncertainty']) {
        map.addSource(id, { type: 'geojson', data: empty });
      }

      map.addLayer({ id: 'river-fill', type: 'fill', source: 'river', paint: { 'fill-color': '#183B4E', 'fill-opacity': 0.72 } });
      map.addLayer({ id: 'zones-fill', type: 'fill', source: 'zones', paint: { 'fill-color': '#11161C', 'fill-opacity': 0.18 } });
      map.addLayer({ id: 'zones-line', type: 'line', source: 'zones', paint: { 'line-color': '#4B5563', 'line-width': 1.2, 'line-dasharray': [3, 2] } });
      map.addLayer({ id: 'selected-zone-line', type: 'line', source: 'selected-zone', paint: { 'line-color': '#E3A008', 'line-width': 2.5 } });
      map.addLayer({ id: 'flood-fill', type: 'fill', source: 'flood', paint: { 'fill-color': '#2F7F8F', 'fill-opacity': 0.58 } });
      map.addLayer({ id: 'flood-line', type: 'line', source: 'flood', paint: { 'line-color': '#56B6C2', 'line-width': 1.2 } });
      map.addLayer({
        id: 'roads-line',
        type: 'line',
        source: 'roads',
        paint: {
          'line-color': ['case', ['==', ['get', 'blocked'], true], '#E5484D', ['==', ['get', 'flood_penalized'], true], '#F5A524', '#8B949E'],
          'line-width': ['case', ['==', ['get', 'blocked'], true], 3.2, 2],
        },
      });
      map.addLayer({ id: 'routes-line', type: 'line', source: 'routes', paint: { 'line-color': '#3FB950', 'line-width': 3.2 } });
      map.addLayer({ id: 'facilities-pt', type: 'circle', source: 'facilities', paint: { 'circle-radius': 6.5, 'circle-color': '#E3A008', 'circle-stroke-width': 1.5, 'circle-stroke-color': '#0B0E12' } });
      map.addLayer({ id: 'teams-pt', type: 'circle', source: 'teams', paint: { 'circle-radius': 5, 'circle-color': '#3FB950', 'circle-stroke-width': 1.5, 'circle-stroke-color': '#0B0E12' } });
      map.addLayer({ id: 'uncertainty-fill', type: 'fill', source: 'uncertainty', paint: { 'fill-color': '#E3A008', 'fill-opacity': 0.25 } });
      map.addLayer({ id: 'uncertainty-line', type: 'line', source: 'uncertainty', paint: { 'line-color': '#E3A008', 'line-width': 1.5 } });
      map.addLayer({
        id: 'detections-pt',
        type: 'circle',
        source: 'detections',
        paint: {
          'circle-radius': 6,
          'circle-color': ['match', ['get', 'class_name'], 'person', '#3FB950', 'vehicle', '#F5A524', 'building', '#E5484D', '#C9D1D9'],
          'circle-stroke-width': 1.5,
          'circle-stroke-color': '#0B0E12',
        },
      });

      map.on('mouseenter', 'detections-pt', () => { map.getCanvas().style.cursor = 'pointer'; });
      map.on('mouseleave', 'detections-pt', () => { map.getCanvas().style.cursor = ''; });
      map.on('click', 'detections-pt', (e) => {
        const detId = e.features?.[0]?.properties?.id;
        const found = detsRef.current.find((d) => d.id === detId);
        if (found) onSelectDetection(found);
      });

      setMapReady(true);
    });

    return () => {
      ro.disconnect();
      map.remove();
      mapRef.current = null;
      setMapReady(false);
    };
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady) return;

    const zoneFc: GeoJSON.FeatureCollection = {
      type: 'FeatureCollection',
      features: zones.map((z) => ({
        type: 'Feature',
        geometry: { type: 'Polygon', coordinates: [z.polygon] },
        properties: { zone_id: z.zone_id, name: z.name },
      })),
    };
    const selZone = zones.find((z) => z.zone_id === selectedZoneId);
    const selFc: GeoJSON.FeatureCollection = {
      type: 'FeatureCollection',
      features: selZone
        ? [{ type: 'Feature', geometry: { type: 'Polygon', coordinates: [selZone.polygon] }, properties: { zone_id: selZone.zone_id } }]
        : [],
    };
    const teamFc: GeoJSON.FeatureCollection = {
      type: 'FeatureCollection',
      features: allocations
        .map((a) => {
          const z = zones.find((zz) => zz.zone_id === a.zone_id);
          if (!z) return null;
          return {
            type: 'Feature' as const,
            geometry: { type: 'Point' as const, coordinates: [z.centroid_lon, z.centroid_lat] },
            properties: { id: a.allocation_id, unit: a.resource_type },
          };
        })
        .filter((f): f is NonNullable<typeof f> => f !== null),
    };
    const detFc: GeoJSON.FeatureCollection = {
      type: 'FeatureCollection',
      features: detections
        .filter((d) => d.lat !== null && d.lon !== null)
        .map((d) => ({
          type: 'Feature',
          geometry: { type: 'Point', coordinates: [d.lon as number, d.lat as number] },
          properties: { id: d.id, class_name: d.class_name },
        })),
    };

    if (river) (map.getSource('river') as maplibregl.GeoJSONSource | undefined)?.setData(river);
    (map.getSource('zones') as maplibregl.GeoJSONSource | undefined)?.setData(zoneFc);
    (map.getSource('selected-zone') as maplibregl.GeoJSONSource | undefined)?.setData(selFc);
    if (flood) (map.getSource('flood') as maplibregl.GeoJSONSource | undefined)?.setData(flood);
    if (roads) (map.getSource('roads') as maplibregl.GeoJSONSource | undefined)?.setData(roads);
    if (routes) (map.getSource('routes') as maplibregl.GeoJSONSource | undefined)?.setData(routes);
    if (facilities) (map.getSource('facilities') as maplibregl.GeoJSONSource | undefined)?.setData(facilities);
    (map.getSource('teams') as maplibregl.GeoJSONSource | undefined)?.setData(teamFc);
    (map.getSource('detections') as maplibregl.GeoJSONSource | undefined)?.setData(detFc);
  }, [mapReady, zones, selectedZoneId, river, flood, roads, routes, facilities, allocations, detections]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady) return;
    if (selectedDetection && selectedDetection.lat !== null && selectedDetection.lon !== null) {
      const circle = makeCirclePolygon(selectedDetection.lon, selectedDetection.lat, selectedDetection.uncertainty_m ?? 8);
      (map.getSource('uncertainty') as maplibregl.GeoJSONSource | undefined)?.setData(circle);
      map.easeTo({ center: [selectedDetection.lon, selectedDetection.lat], zoom: Math.max(map.getZoom(), 13.5), duration: 0 });
    }
  }, [mapReady, selectedDetection]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady) return;
    map.setLayoutProperty('river-fill', 'visibility', layers.river ? 'visible' : 'none');
    map.setLayoutProperty('flood-fill', 'visibility', layers.flood ? 'visible' : 'none');
    map.setLayoutProperty('flood-line', 'visibility', layers.flood ? 'visible' : 'none');
    map.setLayoutProperty('zones-line', 'visibility', layers.zones ? 'visible' : 'none');
    map.setLayoutProperty('roads-line', 'visibility', layers.roads ? 'visible' : 'none');
    map.setLayoutProperty('routes-line', 'visibility', layers.routes ? 'visible' : 'none');
    map.setLayoutProperty('facilities-pt', 'visibility', layers.facilities ? 'visible' : 'none');
    map.setLayoutProperty('teams-pt', 'visibility', layers.teams ? 'visible' : 'none');
    map.setLayoutProperty('detections-pt', 'visibility', layers.detections ? 'visible' : 'none');
    map.setLayoutProperty('raster-base', 'visibility', layers.raster ? 'visible' : 'none');
  }, [mapReady, layers]);

  const activeZoneName = zones.find((z) => z.zone_id === selectedZoneId)?.name ?? 'ALL';

  return (
    <div className="map-wrap">
      <div className="map-toolbar">
        <div className="topbar-group" style={{ flexWrap: 'wrap' }}>
          {(['river', 'flood', 'zones', 'roads', 'routes', 'facilities', 'teams', 'detections', 'raster'] as const).map((key) => (
            <button
              key={key}
              type="button"
              className={`toggle-btn ${layers[key] ? 'active' : ''}`} aria-pressed={layers[key]}
              onClick={() => setLayers((prev) => ({ ...prev, [key]: !prev[key] }))}
            >
              {key.toUpperCase()}
            </button>
          ))}
        </div>
        <span className="mono dim">ZONE: {activeZoneName} | {cursorCoord}</span>
      </div>
      {mapError ? (
        <div className="mono critical" style={{ padding: 20 }}>{mapError}</div>
      ) : (
        <div ref={containerRef} className="map-canvas" data-testid="ops-map" />
      )}
      <div className="map-legend">
        <span style={{ color: '#38BDF8' }}>■ RIVER</span>
        <span style={{ color: '#56B6C2' }}>■ FLOOD</span>
        <span style={{ color: '#E5484D' }}>━ BLOCKED</span>
        <span style={{ color: '#3FB950' }}>━ SAFE ROUTE</span>
        <span style={{ color: '#E3A008' }}>● DEPOT/FAC</span>
        <span style={{ color: '#F5A524' }}>● DETECTIONS</span>
      </div>
    </div>
  );
}
