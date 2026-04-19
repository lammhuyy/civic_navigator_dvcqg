import { cp, mkdir } from "node:fs/promises"
// Copy MV3 manifest into dist so Chrome can load the unpacked build.
const src = new URL("../manifest.json", import.meta.url)
const dest = new URL("../dist/manifest.json", import.meta.url)

await mkdir(new URL("../dist", import.meta.url), { recursive: true })
await cp(src, dest)
