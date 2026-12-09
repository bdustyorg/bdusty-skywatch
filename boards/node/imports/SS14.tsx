import type { DiodeProps } from "@tscircuit/props"

const pinLabels = {
  pin1: ["anode","pos"],
  pin2: ["cathode","neg"]
} as const

export const SS14 = (props: DiodeProps) => {
  const { name = "D1", ...restProps } = props

  return (
    <diode
      name={name}
      pinLabels={pinLabels}
      supplierPartNumbers={{
  "jlcpcb": [
    "C2909920"
  ]
}}
      manufacturerPartNumber="SS14"
      footprint="diode_p3.2001mm_pw1.2mm_ph1.2mm_rounded0_cyw4.9001mm_cyh2.3mm_anodepin1"
      cadModel={{
        objUrl: "https://modelcdn.tscircuit.com/easyeda_models/assets/C2909920.obj?uuid=0d821e3165f64fc68e9d95ec121d08bb",
        stepUrl: "https://modelcdn.tscircuit.com/easyeda_models/assets/C2909920.step?uuid=0d821e3165f64fc68e9d95ec121d08bb",
        pcbRotationOffset: 0,
        modelOriginPosition: { x: -0.000012699999956566899, y: 0, z: -0.18 },
      }}
      {...restProps}
    />
  )
}