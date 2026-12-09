import type { InductorProps } from "@tscircuit/props"

export const LQG18HN18NJ00D = (props: Omit<InductorProps, "inductance">) => {
  return (
    <inductor
      inductance="18nH"
      supplierPartNumbers={{
  "jlcpcb": [
    "C98007"
  ]
}}
      manufacturerPartNumber="LQG18HN18NJ00D"
      footprint="smdpads2_p1.3998mm_pw0.8mm_ph0.864mm_cyw2.6998mm_cyh1.364mm"
      cadModel={{
        objUrl: "https://modelcdn.tscircuit.com/easyeda_models/assets/C98007.obj?uuid=d91232690bba438d92396f0d32be2dad",
        stepUrl: "https://modelcdn.tscircuit.com/easyeda_models/assets/C98007.step?uuid=d91232690bba438d92396f0d32be2dad",
        pcbRotationOffset: 180,
        modelOriginPosition: { x: -0.000012700000070253736, y: 0.000012700000070253736, z: -0.41 },
      }}
      {...props}
    />
  )
}