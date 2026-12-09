import type { ChipProps } from "@tscircuit/props"

const pinLabels = {
  pin1: ["A"],
  pin2: ["NC"],
  pin3: ["C"]
} as const

const pinAttributes = {
  pin2: {doNotConnect: true}
} as const

export const BAT54W_L4 = (props: ChipProps<typeof pinLabels>) => {
  return (
    <chip
      pinLabels={pinLabels}
      pinAttributes={pinAttributes}
      supplierPartNumbers={{
  "jlcpcb": [
    "C2919783"
  ]
}}
      manufacturerPartNumber="BAT54W L4"
      footprint={<footprint>
        <smtpad portHints={["pin1"]} pcbX="0.94996mm" pcbY="-0.649986mm" width="0.9189974mm" height="0.5249926mm" shape="rect" />
<smtpad portHints={["pin2"]} pcbX="0.94996mm" pcbY="0.649986mm" width="0.9189974mm" height="0.5249926mm" shape="rect" />
<smtpad portHints={["pin3"]} pcbX="-0.94996mm" pcbY="0mm" width="0.9189974mm" height="0.5249926mm" shape="rect" />
<silkscreenpath route={[{"x":0.6349491999999941,"y":-0.20723860000001082},{"x":0.6349491999999941,"y":0.207441799999998}]} />
<silkscreenpath route={[{"x":-0.6250432000000075,"y":-0.4399026000000106},{"x":-0.6250432000000075,"y":-1.0598912000000098}]} />
<silkscreenpath route={[{"x":-0.6250432000000075,"y":-1.0598912000000098},{"x":0.614933999999991,"y":-1.0598912000000098},{"x":0.6249415999999997,"y":-1.0598912000000098}]} />
<silkscreenpath route={[{"x":-0.6250432000000075,"y":1.060094399999997},{"x":0.6249415999999997,"y":1.060094399999997}]} />
<silkscreenpath route={[{"x":-0.6250432000000075,"y":1.060094399999997},{"x":-0.6250432000000075,"y":0.4427474000000018}]} />
<silkscreencircle pcbX="0.919988mm" pcbY="-1.199896mm" radius="0.07493mm" />
<silkscreentext text="{NAME}" pcbX="0.010414mm" pcbY="2.063752mm" anchorAlignment="center" fontSize="1mm" />
<courtyardoutline outline={[{"x":-1.6594587000000018,"y":1.2500995999999986},{"x":1.6594587000000018,"y":1.2500995999999986},{"x":1.6594587000000018,"y":-1.2498964000000115},{"x":-1.6594587000000018,"y":-1.2498964000000115},{"x":-1.6594587000000018,"y":1.2500995999999986}]} />
      </footprint>}
      cadModel={{
        objUrl: "https://modelcdn.tscircuit.com/easyeda_models/assets/C2919783.obj?uuid=d49922451a7443fc85b6a26e646061cd",
        stepUrl: "https://modelcdn.tscircuit.com/easyeda_models/assets/C2919783.step?uuid=d49922451a7443fc85b6a26e646061cd",
        pcbRotationOffset: 0,
        modelOriginPosition: { x: 0.00003809999999759839, y: -0.00010160000000780656, z: -0.05 },
      }}
      {...props}
    />
  )
}