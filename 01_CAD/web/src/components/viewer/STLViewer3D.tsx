"use client";

import { Suspense, useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState, useSyncExternalStore, type KeyboardEvent } from "react";
import { Canvas, useLoader } from "@react-three/fiber";
import { Edges, OrbitControls } from "@react-three/drei";
import { STLLoader } from "three/examples/jsm/loaders/STLLoader.js";
import * as THREE from "three";
import type { OrbitControls as OrbitControlsImpl } from "three-stdlib";

export interface MeshData {
  vertices: number[];
  normals: number[];
}

export interface ViewerControls {
  zoomIn: () => void;
  zoomOut: () => void;
  /** 처음 시점(등각)으로 */
  reset: () => void;
  /** 15도 걸음으로 돌린다. 화살표 키가 쓴다 */
  rotate: (azimuth: number, polar: number) => void;
}

interface SceneProps {
  wireframe: boolean;
  /** 같은 함수를 계속 넘긴다(useCallback). 바뀌면 시점을 다시 맞춘다 */
  onReady: (controls: ViewerControls) => void;
  /** 맞춘 거리 대비 배율(%) */
  onZoom: (percent: number) => void;
}

const FOV = 50;
const ISO = new THREE.Vector3(1, 1, 1).normalize();
const LIGHT = new THREE.Vector3(0.3, 0.8, 0.5).normalize();
const STEP = THREE.MathUtils.degToRad(15);
const KEYS: Record<string, [number, number]> = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] };

// next-themes 상태는 html 속성을 바꾸기 전에 먼저 바뀌므로, 속성이 바뀐 뒤의 토큰 값을 읽으려고 속성 자체를 듣는다
function subscribeTheme(onChange: () => void) {
  const o = new MutationObserver(onChange);
  o.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
  return () => o.disconnect();
}
function readTokens() {
  const s = getComputedStyle(document.documentElement);
  return `${s.getPropertyValue("--canvas").trim()} ${s.getPropertyValue("--stroke").trim()}`;
}

function Scene({
  source,
  keepNormals,
  wireframe,
  onReady,
  onZoom,
}: SceneProps & {
  source: THREE.BufferGeometry;
  keepNormals: boolean;
}) {
  const controls = useRef<OrbitControlsImpl>(null);
  const tokens = useSyncExternalStore(subscribeTheme, readTokens, () => "");
  const [reduced] = useState(() => matchMedia("(prefers-reduced-motion: reduce)").matches);

  // 면은 선 색을 캔버스 색에 12~34% 섞는다(디자인_양식.md 7절). 빛 쪽을 향한 면일수록 짙다
  const { geometry, line } = useMemo(() => {
    const [canvas, stroke] = tokens.split(" ").map((v) => new THREE.Color(v || "#888888"));
    // CSS의 color-mix처럼 sRGB 값으로 섞는다. 선형 값으로 섞으면 어두운 테마에서 면이 훨씬 밝아진다
    const from = canvas.clone().convertLinearToSRGB();
    const to = stroke.clone().convertLinearToSRGB();
    const g = source.clone();
    if (!keepNormals) g.computeVertexNormals();
    g.center();
    g.computeBoundingSphere();
    const n = g.getAttribute("normal");
    const colors = new Float32Array(n.count * 3);
    const c = new THREE.Color();
    for (let i = 0; i < n.count; i++) {
      const k = 0.12 + 0.22 * Math.max(0, n.getX(i) * LIGHT.x + n.getY(i) * LIGHT.y + n.getZ(i) * LIGHT.z);
      c.lerpColors(from, to, k).convertSRGBToLinear().toArray(colors, i * 3);
    }
    g.setAttribute("color", new THREE.BufferAttribute(colors, 3));
    return { geometry: g, line: stroke };
  }, [source, keepNormals, tokens]);
  useEffect(() => () => geometry.dispose(), [geometry]);

  const fit = ((geometry.boundingSphere?.radius ?? 1) / Math.sin(THREE.MathUtils.degToRad(FOV / 2))) * 1.1;

  useLayoutEffect(() => {
    const c = controls.current;
    if (!c) return;
    const camera = c.object as THREE.PerspectiveCamera;
    camera.near = fit / 100;
    camera.far = fit * 100;
    camera.updateProjectionMatrix();
    camera.position.copy(ISO).multiplyScalar(fit);
    c.target.set(0, 0, 0);
    c.update();
    c.saveState();
    const dolly = (f: number) => {
      camera.position.sub(c.target).multiplyScalar(f).add(c.target);
      c.update();
    };
    onReady({
      zoomIn: () => dolly(0.8),
      zoomOut: () => dolly(1.25),
      reset: () => c.reset(),
      rotate: (az, pol) => {
        c.setAzimuthalAngle(c.getAzimuthalAngle() + az * STEP);
        c.setPolarAngle(c.getPolarAngle() + pol * STEP);
      },
    });
  }, [source, fit, onReady]);

  return (
    <>
      <mesh geometry={geometry}>
        {/* 와이어프레임은 면을 비우고 뒤쪽 선까지 보인다 */}
        <meshBasicMaterial vertexColors visible={!wireframe} polygonOffset polygonOffsetFactor={1} polygonOffsetUnits={1} />
        <Edges threshold={15} color={line} depthTest={!wireframe} />
      </mesh>
      <OrbitControls
        ref={controls}
        enableDamping={!reduced}
        dampingFactor={0.1}
        autoRotate={false}
        onChange={() => {
          const c = controls.current;
          if (c) onZoom(Math.round((fit / c.object.position.distanceTo(c.target)) * 100));
        }}
      />
    </>
  );
}

/** STL 원본을 브라우저가 바로 읽는다 */
function FileScene({ url, ...rest }: SceneProps & { url: string }) {
  const source = useLoader(STLLoader, url);
  return <Scene source={source} keepNormals={false} {...rest} />;
}

/** 서버가 STEP·IGES에서 바꾼 정점과 법선 */
function BufferScene({ mesh, ...rest }: SceneProps & { mesh: MeshData }) {
  const source = useMemo(() => {
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.Float32BufferAttribute(mesh.vertices, 3));
    if (mesh.normals.length > 0) g.setAttribute("normal", new THREE.Float32BufferAttribute(mesh.normals, 3));
    return g;
  }, [mesh]);
  useEffect(() => () => source.dispose(), [source]);
  return <Scene source={source} keepNormals={mesh.normals.length > 0} {...rest} />;
}

export default function STLViewer3D({
  fileUrl,
  meshData,
  label,
  onReady,
  ...rest
}: SceneProps & {
  fileUrl?: string;
  meshData?: MeshData;
  /** 파일 이름. 이름 끝에 조작법을 붙인다 */
  label: string;
}) {
  const api = useRef<ViewerControls | null>(null);
  const ready = useCallback(
    (c: ViewerControls) => {
      api.current = c;
      onReady(c);
    },
    [onReady],
  );

  const onKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
    const d = KEYS[e.key];
    if (!d || !api.current || e.altKey || e.ctrlKey || e.metaKey) return; // Alt+화살표 같은 브라우저 단축키는 막지 않는다
    e.preventDefault();
    api.current.rotate(d[0], d[1]);
  };

  return (
    <div className="m3d" role="img" tabIndex={0} aria-label={`${label} 3D 모델. 끌거나 화살표 키로 돌립니다`} onKeyDown={onKeyDown}>
      {/* 배경을 비워 캔버스 면(--canvas)과 점 격자가 그대로 보이게 한다. flat: 톤 매핑이 토큰 색을 바꾸지 않게 */}
      <Canvas flat camera={{ fov: FOV }}>
        {/* 파일을 읽는 동안의 대기를 캔버스 안에서 받는다. 밖으로 새면 개발 모드(StrictMode)에서 fiber가 WebGL 컨텍스트를 끊는다 */}
        <Suspense fallback={null}>
          {fileUrl ? (
            <FileScene url={fileUrl} onReady={ready} {...rest} />
          ) : meshData ? (
            <BufferScene mesh={meshData} onReady={ready} {...rest} />
          ) : null}
        </Suspense>
      </Canvas>
    </div>
  );
}
