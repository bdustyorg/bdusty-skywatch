import type { ChipProps } from "@tscircuit/props"

const pinLabels = {
  pin1: ["GND4"],
  pin2: ["IN"],
  pin3: ["GND2"],
  pin4: ["GND1"],
  pin5: ["OUT"],
  pin6: ["GND3"]
} as const

const pinAttributes = {
  pin1: {requiresGround: true},
  pin3: {requiresGround: true},
  pin4: {requiresGround: true},
  pin6: {requiresGround: true}
} as const

export const TA1090EC = (props: ChipProps<typeof pinLabels>) => {
  return (
    <chip
      pinLabels={pinLabels}
      pinAttributes={pinAttributes}
      supplierPartNumbers={{
  "jlcpcb": [
    "C20415295"
  ]
}}
      manufacturerPartNumber="TA1090EC"
      footprint={<footprint>
        <smtpad portHints={["pin4"]} pcbX="1.61624645mm" pcbY="-1.27mm" width="1.3999972mm" height="0.7400036mm" shape="rect" />
<smtpad portHints={["pin3"]} pcbX="-1.46375755mm" pcbY="-1.27mm" width="1.3999972mm" height="0.7400036mm" shape="rect" />
<smtpad portHints={["pin5"]} pcbX="1.61624645mm" pcbY="0mm" width="1.3999972mm" height="0.7400036mm" shape="rect" />
<smtpad portHints={["pin2"]} pcbX="-1.46375755mm" pcbY="0mm" width="1.3999972mm" height="0.7400036mm" shape="rect" />
<smtpad portHints={["pin6"]} pcbX="1.61624645mm" pcbY="1.27mm" width="1.3999972mm" height="0.7400036mm" shape="rect" />
<smtpad portHints={["pin1"]} pcbX="-1.16124355mm" pcbY="1.27mm" width="2.310003mm" height="0.7400036mm" shape="rect" />
<silkscreenpath route={[{"x":1.0274490499999729,"y":2.1285707999999204},{"x":2.8048394499999176,"y":2.1285707999999204},{"x":2.8048394499999176,"y":-2.128596199999947},{"x":1.0274490499999729,"y":-2.128596199999947}]} />
<silkscreenpath route={[{"x":-0.8749347499999658,"y":2.1285707999999204},{"x":-2.6523251500000242,"y":2.1285707999999204},{"x":-2.6523251500000242,"y":-2.128596199999947},{"x":-0.8749347499999658,"y":-2.128596199999947}]} />
<silkscreencircle pcbX="-3.08376955mm" pcbY="1.279906mm" radius="0.130048mm" />
<silkscreentext text="{NAME}" pcbX="-0.21585555mm" pcbY="3.1336mm" anchorAlignment="center" fontSize="1mm" />
<courtyardoutline outline={[{"x":-2.566245050000134,"y":2.1499962000000323},{"x":2.5662450500000205,"y":2.1499962000000323},{"x":2.5662450500000205,"y":-2.1499962000000323},{"x":-2.566245050000134,"y":-2.1499962000000323},{"x":-2.566245050000134,"y":2.1499962000000323}]} />
      </footprint>}
      cadModel={{
        objUrl: "https://modelcdn.tscircuit.com/easyeda_models/assets/C20415295.obj?uuid=059f4758e1cd4bbdad0185b5e60e3840",
        stepUrl: "https://modelcdn.tscircuit.com/easyeda_models/assets/C20415295.step?uuid=059f4758e1cd4bbdad0185b5e60e3840",
        pcbRotationOffset: 0,
        modelOriginPosition: { x: -0.07624444999987645, y: 0, z: 0 },
      }}
      {...props}
    />
  )
}