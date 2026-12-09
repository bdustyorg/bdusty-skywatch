import type { ChipProps } from "@tscircuit/props"

const pinLabels = {
  pin1: ["VCC"],
  pin2: ["MPPSET"],
  pin3: ["STAT1"],
  pin4: ["TS"],
  pin5: ["STAT2"],
  pin6: ["VREF"],
  pin7: ["TERM_EN"],
  pin8: ["VFB"],
  pin9: ["SRN"],
  pin10: ["SRP"],
  pin11: ["GND"],
  pin12: ["REGN"],
  pin13: ["LODRV"],
  pin14: ["PH"],
  pin15: ["HIDRV"],
  pin16: ["BTST"],
  pin17: ["EP"]
} as const

const pinAttributes = {
  pin1: {requiresPower: true},
  pin11: {requiresGround: true}
} as const

const footprinterPinLabels = {
  ...pinLabels,
  "pin17": [...pinLabels["pin17"], "thermalpad"],
} as const

export const BQ24650RVAR = (props: ChipProps<typeof pinLabels>) => {
  return (
    <chip
      pinLabels={footprinterPinLabels}
      supplierPartNumbers={{
  "jlcpcb": [
    "C53712"
  ]
}}
      manufacturerPartNumber="BQ24650RVAR"
      footprint="qfn16_thermalpad2.14mmx2.14mm_h4.18mm_pw0.28mm_pl0.66mm_pin1location(bottomside,left)"
      cadModel={{
        objUrl: "https://modelcdn.tscircuit.com/easyeda_models/assets/C53712.obj?uuid=0248695823ff4ca7a70eb2f6fde20dd2",
        stepUrl: "https://modelcdn.tscircuit.com/easyeda_models/assets/C53712.step?uuid=0248695823ff4ca7a70eb2f6fde20dd2",
        pcbRotationOffset: 90,
        modelOriginPosition: { x: 0, y: 0, z: -0.02 },
      }}
      {...props}
    />
  )
}