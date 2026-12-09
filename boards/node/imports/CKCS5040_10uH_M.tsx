import type { InductorProps } from "@tscircuit/props"

export const CKCS5040_10uH_M = (props: Omit<InductorProps, "inductance">) => {
  return (
    <inductor
      inductance="10uH"
      supplierPartNumbers={{
  "jlcpcb": [
    "C354610"
  ]
}}
      manufacturerPartNumber="CKCS5040-10uH/M"
      footprint="smdpads2_p4mm_pw1.7mm_ph4.5mm_cyw6.2mm_cyh5.5mm"
      cadModel={{
        objUrl: "https://modelcdn.tscircuit.com/easyeda_models/assets/C354610.obj?uuid=d3c5f83265e144f68b1cd30e20d41bd6",
        stepUrl: "https://modelcdn.tscircuit.com/easyeda_models/assets/C354610.step?uuid=d3c5f83265e144f68b1cd30e20d41bd6",
        pcbRotationOffset: 0,
        modelOriginPosition: { x: 0.00005080000005364127, y: 0.00005000000011379235, z: 0 },
      }}
      {...props}
    />
  )
}