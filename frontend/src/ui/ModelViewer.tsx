import { useEffect, useRef, useState } from 'react';
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { PLYLoader } from 'three/addons/loaders/PLYLoader.js';
import { Spinner } from './kit';

export default function ModelViewer({ url, height = 420 }: { url: string; height?: number }) {
  const host = useRef<HTMLDivElement>(null);
  const [status, setStatus] = useState<'loading' | 'ready' | 'error'>('loading');

  useEffect(() => {
    const el = host.current;
    if (!el) return;
    const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    renderer.setSize(el.clientWidth, height);
    el.appendChild(renderer.domElement);

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(40, el.clientWidth / height, 0.5, 2000);
    camera.position.set(0, -70, 70);
    camera.up.set(0, 0, 1);
    const controls = new OrbitControls(camera, renderer.domElement);
    controls.enableDamping = true;
    scene.add(new THREE.HemisphereLight(0xffffff, 0x8899aa, 1.6));
    const key = new THREE.DirectionalLight(0xffffff, 1.4);
    key.position.set(30, -40, 80);
    scene.add(key);

    let frame = 0;
    let disposed = false;
    const animate = () => {
      controls.update();
      renderer.render(scene, camera);
      frame = requestAnimationFrame(animate);
    };

    new PLYLoader().load(
      url,
      (geometry) => {
        if (disposed) return;
        geometry.computeBoundingBox();
        const box = geometry.boundingBox!;
        const center = box.getCenter(new THREE.Vector3());
        geometry.translate(-center.x, -center.y, -box.min.z);
        const hasFaces = !!geometry.index && geometry.index.count > 0;
        let object: THREE.Object3D;
        if (hasFaces) {
          geometry.computeVertexNormals();
          object = new THREE.Mesh(
            geometry,
            new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.55, metalness: 0.02, side: THREE.DoubleSide }),
          );
        } else {
          object = new THREE.Points(geometry, new THREE.PointsMaterial({ size: 0.18, vertexColors: true }));
        }
        scene.add(object);
        const size = box.getSize(new THREE.Vector3()).length();
        camera.position.set(0, size * 0.9, size * 0.8);
        controls.target.set(0, 0, 2);
        setStatus('ready');
      },
      undefined,
      () => setStatus('error'),
    );
    animate();

    const onResize = () => {
      camera.aspect = el.clientWidth / height;
      camera.updateProjectionMatrix();
      renderer.setSize(el.clientWidth, height);
    };
    window.addEventListener('resize', onResize);
    return () => {
      disposed = true;
      cancelAnimationFrame(frame);
      window.removeEventListener('resize', onResize);
      controls.dispose();
      renderer.dispose();
      el.removeChild(renderer.domElement);
    };
  }, [url, height]);

  return (
    <div className="model-viewer" ref={host} style={{ height }}>
      {status === 'loading' && <div className="model-overlay"><Spinner label="Loading 3D model…" /></div>}
      {status === 'error' && <div className="model-overlay">Could not load this model.</div>}
      {status === 'ready' && <span className="model-hint">Drag to rotate · scroll or pinch to zoom · right-drag to pan</span>}
    </div>
  );
}
