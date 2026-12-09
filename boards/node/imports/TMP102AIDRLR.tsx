import type { ChipProps } from "@tscircuit/props"

const pinLabels = {
  pin1: ["SCL"],
  pin2: ["GND"],
  pin3: ["ALERT"],
  pin4: ["ADD0"],
  pin5: ["V_POS"],
  pin6: ["SDA"]
} as const

const pinAttributes = {
  pin2: {requiresGround: true}
} as const

export const TMP102AIDRLR = (props: ChipProps<typeof pinLabels>) => {
  return (
    <chip
      pinLabels={pinLabels}
      pinAttributes={pinAttributes}
      supplierPartNumbers={{
  "jlcpcb": [
    "C99269"
  ]
}}
      manufacturerPartNumber="TMP102AIDRLR"
      footprint="dfn6_p0.5mm_w2.0999mm_pw0.3mm_pl0.5mm_pin1location(leftside,bottom)"
      cadModel={{
        objUrl: "https://modelcdn.tscircuit.com/easyeda_models/assets/C99269.obj?uuid=16f62fa8a78d4cfc92151eff9dc54a6e",
        stepUrl: "https://modelcdn.tscircuit.com/easyeda_models/assets/C99269.step?uuid=16f62fa8a78d4cfc92151eff9dc54a6e",
        pcbRotationOffset: 0,
        modelOriginPosition: { x: -0.0008636000002297806, y: -0.00993140000002768, z: -0.02 },
      }}
      {...props}
    />
  )
}