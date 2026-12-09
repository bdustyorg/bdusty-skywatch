import type { ChipProps } from "@tscircuit/props"

const pinLabels = {
  pin1: ["Vbias"],
  pin2: ["RFIN"],
  pin3: ["NC4"],
  pin4: ["NC3"],
  pin5: ["NC2"],
  pin6: ["SHUTDOWN"],
  pin7: ["RFOUT"],
  pin8: ["NC1"],
  pin9: ["EP"]
} as const

const pinAttributes = {
  pin3: {doNotConnect: true},
  pin4: {doNotConnect: true},
  pin5: {doNotConnect: true},
  pin8: {doNotConnect: true}
} as const

const footprinterPinLabels = {
  ...pinLabels,
  "pin9": [...pinLabels["pin9"], "thermalpad"],
} as const

export const QPL9547TR7 = (props: ChipProps<typeof pinLabels>) => {
  return (
    <chip
      pinLabels={footprinterPinLabels}
      pinAttributes={pinAttributes}
      supplierPartNumbers={{
  "jlcpcb": [
    "C5367093"
  ]
}}
      manufacturerPartNumber="QPL9547TR7"
      footprint="dfn8_thermalpad0.9mmx1.6mm_p0.5mm_w2.37mm_pw0.28mm_pl0.51mm"
      cadModel={{
        objUrl: "https://modelcdn.tscircuit.com/easyeda_models/assets/C5367093.obj?uuid=bd1a2c7796894aa1a70e33216dec2947",
        stepUrl: "https://modelcdn.tscircuit.com/easyeda_models/assets/C5367093.step?uuid=bd1a2c7796894aa1a70e33216dec2947",
        pcbRotationOffset: 0,
        modelOriginPosition: { x: 0.000012700000070253736, y: 0, z: -0.02 },
      }}
      {...props}
    />
  )
}