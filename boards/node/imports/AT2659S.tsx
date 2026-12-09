import type { ChipProps } from "@tscircuit/props"

const pinLabels = {
  pin1: ["RFIN"],
  pin2: ["GND2"],
  pin3: ["GND1"],
  pin4: ["RFOUT"],
  pin5: ["SHDN"],
  pin6: ["VDD"]
} as const

const pinAttributes = {
  pin2: {requiresGround: true},
  pin3: {requiresGround: true}
} as const

export const AT2659S = (props: ChipProps<typeof pinLabels>) => {
  return (
    <chip
      pinLabels={pinLabels}
      pinAttributes={pinAttributes}
      supplierPartNumbers={{
  "jlcpcb": [
    "C883443"
  ]
}}
      manufacturerPartNumber="AT2659S"
      footprint="soic6_p0.95mm_w3.8mm_pl1.1mm_pin1location(rightside,bottom)"
      cadModel={{
        objUrl: "https://modelcdn.tscircuit.com/easyeda_models/assets/C883443.obj?uuid=229b69761e2c45dba6a83d8866dec72d",
        stepUrl: "https://modelcdn.tscircuit.com/easyeda_models/assets/C883443.step?uuid=229b69761e2c45dba6a83d8866dec72d",
        pcbRotationOffset: 180,
        modelOriginPosition: { x: 0.000025399999913133797, y: -0.0000889000000370288, z: -0.048939 },
      }}
      {...props}
    />
  )
}