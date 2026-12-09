import type { ChipProps } from "@tscircuit/props"

const pinLabels = {
  pin1: ["VPOS1"],
  pin2: ["INHI"],
  pin3: ["INLO"],
  pin4: ["VPOS2"],
  pin5: ["PWDN"],
  pin6: ["COMM"],
  pin7: ["VSET"],
  pin8: ["VOUT"]
} as const

export const AD8313ARMZ_REEL7 = (props: ChipProps<typeof pinLabels>) => {
  return (
    <chip
      pinLabels={pinLabels}
      supplierPartNumbers={{
  "jlcpcb": [
    "C481897"
  ]
}}
      manufacturerPartNumber="AD8313ARMZ-REEL7"
      footprint="dfn8_pillpads_p0.65mm_w5.98mm_pw0.36mm_pl1.69mm_pin1location(leftside,bottom)"
      cadModel={{
        objUrl: "https://modelcdn.tscircuit.com/easyeda_models/assets/C481897.obj?uuid=c46b6304dec345328c3b99b7d4160b3a",
        stepUrl: "https://modelcdn.tscircuit.com/easyeda_models/assets/C481897.step?uuid=c46b6304dec345328c3b99b7d4160b3a",
        pcbRotationOffset: 0,
        modelOriginPosition: { x: 0, y: 0, z: 0 },
      }}
      {...props}
    />
  )
}