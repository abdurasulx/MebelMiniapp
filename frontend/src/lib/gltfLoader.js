import { DRACOLoader } from "three/examples/jsm/loaders/DRACOLoader.js";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";

// AI yaratgan GLB'lar Draco bilan siqilgan — dekoder public/draco/ ichida (tashqi CDN'siz).
const draco = new DRACOLoader().setDecoderPath(`${import.meta.env.BASE_URL}draco/`);

export function createGltfLoader() {
  return new GLTFLoader().setDRACOLoader(draco);
}
