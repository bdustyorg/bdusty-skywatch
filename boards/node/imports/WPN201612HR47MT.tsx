import type { InductorProps } from "@tscircuit/props"

export const WPN201612HR47MT = (props: Omit<InductorProps, "inductance">) => {
  return (
    <inductor
      inductance="470nH"
      supplierPartNumbers={{
  "jlcpcb": [
    "C97028"
  ]
}}
      manufacturerPartNumber="WPN201612HR47MT"
      footprint="smdpads2_p1.6561mm_pw1mm_ph1.72mm_cyw3.1561mm_cyh2.22mm_pin1location(rightside,top)"
      cadModel={{
        objUrl: "https://modelcdn.tscircuit.com/easyeda_models/assets/C97028.obj?uuid=a9be7e3c8f62405b9a73f36a26d0130f",
        stepUrl: "https://modelcdn.tscircuit.com/easyeda_models/assets/C97028.step?uuid=a9be7e3c8f62405b9a73f36a26d0130f",
        pcbRotationOffset: 90,
        modelOriginPosition: { x: 0, y: 0, z: -0.01 },
      }}
      {...props}
    />
  )
}