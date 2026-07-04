const ellaTrain = new URL("../assets/ella-train.jpg", import.meta.url).href;
const galle = new URL("../assets/galle.jpg", import.meta.url).href;
const kandyTemple = new URL("../assets/kandy-temple.jpg", import.meta.url).href;
const mirissa = new URL("../assets/mirissa.jpg", import.meta.url).href;
const sigiriya = new URL("../assets/sigiriya.jpg", import.meta.url).href;
const yalaLeopard = new URL("../assets/yala-leopard.jpg", import.meta.url).href;

const fallbackRules: Array<[RegExp, string]> = [
  [/yala|safari|wildlife|leopard|park|tissa|tissamaharama/i, yalaLeopard],
  [/mirissa|beach|coast|surf|unawatuna|sea|whale/i, mirissa],
  [/galle|fort|southern/i, galle],
  [/kandy|temple|tooth|cultural|festival/i, kandyTemple],
  [/ella|train|rail|tea|hill|nuwara|adams|adam/i, ellaTrain],
  [/sigiriya|anuradhapura|polonnaruwa|heritage|ruins|ancient/i, sigiriya],
];

export function fallbackImageFor(value: string | undefined) {
  const text = value?.trim() || "Sri Lanka";
  return fallbackRules.find(([pattern]) => pattern.test(text))?.[1] ?? sigiriya;
}
