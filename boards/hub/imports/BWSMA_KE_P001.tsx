import type { ChipProps } from "@tscircuit/props"

const pinLabels = {
  pin1: ["pin1"],
  pin2: ["pin2"],
  pin3: ["pin3"],
  pin4: ["pin4"],
  pin5: ["pin5"]
} as const

export const BWSMA_KE_P001 = (props: ChipProps<typeof pinLabels>) => {
  return (
    <chip
      pinLabels={pinLabels}
      symbol={
        <symbol>
          <schematicrect schX={-0.63} schY={0} width={0.74} height={0.4} strokeWidth={0.02} color="#880000" />
          <schematicrect schX={0.21} schY={0} width={0.54} height={0.4} strokeWidth={0.02} color="#880000" />
          <schematicpath points={[{"x":-0.26,"y":0.16},{"x":-0.06,"y":0.16}]} strokeColor="#880000" />
          <schematicpath points={[{"x":-0.26,"y":-0.16},{"x":-0.06,"y":-0.16}]} strokeColor="#880000" />
          <port name="pin1" pinNumber={1} aliases={["1"]} direction="up" schX={0} schY={0.6} schStemLength={0.4} />
          <port name="pin2" pinNumber={2} aliases={["2"]} direction="up" schX={0.4} schY={0.6} schStemLength={0.4} />
          <port name="pin3" pinNumber={3} aliases={["3"]} direction="down" schX={0.4} schY={-0.6} schStemLength={0.4} />
          <port name="pin4" pinNumber={4} aliases={["4"]} direction="down" schX={0} schY={-0.6} schStemLength={0.4} />
          <port name="pin5" pinNumber={5} aliases={["5"]} direction="right" schX={0.8} schY={0} schStemLength={0.4} />
          <schematiccircle center={{ x: 0.2, y: 0 }} radius={0.04} strokeWidth={0.02} color="#880000" />
          <schematicpath points={[{"x":0.24,"y":0},{"x":0.4,"y":0}]} strokeColor="#880000" />
          <schematictext schX={-0.08} schY={0.84} text="{NAME}" fontSize={0.2} anchor="bottom_center" />
        </symbol>
      }
      supplierPartNumbers={{
  "jlcpcb": [
    "C496550"
  ]
}}
      manufacturerPartNumber="BWSMA-KE-P001"
      footprint={<footprint>
        <smtpad portHints={["pin3"]} pcbX="0mm" pcbY="2.550033mm" width="4.7999904mm" height="1.1999976mm" shape="rect" />
<smtpad portHints={["pin4"]} pcbX="0mm" pcbY="-2.550033mm" width="4.7999904mm" height="1.1999976mm" shape="rect" />
<smtpad portHints={["pin1"]} pcbX="0mm" pcbY="-2.549779mm" width="4.7999904mm" height="1.1999976mm" shape="rect" />
<smtpad portHints={["pin2"]} pcbX="0mm" pcbY="2.550033mm" width="4.7999904mm" height="1.1999976mm" shape="rect" />
<smtpad portHints={["pin5"]} pcbX="0mm" pcbY="0.000127mm" width="4.7999904mm" height="1.1999976mm" shape="rect" />
<silkscreenpath route={[{"x":7.935061600000154,"y":-2.666872999999896},{"x":8.860332800000151,"y":2.689402800000039}]} />
<silkscreenpath route={[{"x":11.545443000000205,"y":-2.666872999999896},{"x":4.417949000000135,"y":-2.666872999999896}]} />
<silkscreenpath route={[{"x":11.545443000000205,"y":2.689402800000039},{"x":4.417949000000135,"y":2.6693367999999964}]} />
<silkscreenpath route={[{"x":4.417949000000135,"y":3.2499808000001167},{"x":4.417949000000135,"y":-3.2500316000000566}]} />
<silkscreenpath route={[{"x":4.417949000000135,"y":-3.2500316000000566},{"x":2.893949000000134,"y":-3.2500316000000566}]} />
<silkscreenpath route={[{"x":11.545443000000205,"y":-2.666872999999896},{"x":12.099899600000072,"y":-2.666872999999896}]} />
<silkscreenpath route={[{"x":11.545443000000205,"y":2.689402800000039},{"x":12.089282400000002,"y":2.689402800000039},{"x":12.099899600000072,"y":2.6999946000001955},{"x":12.099899600000072,"y":-2.6800047999998924}]} />
<silkscreenpath route={[{"x":4.417949000000135,"y":3.2499808000001167},{"x":2.893949000000134,"y":3.2499808000001167},{"x":2.893949000000134,"y":-3.1749745999999277}]} />
<silkscreenpath route={[{"x":11.545443000000205,"y":2.689402800000039},{"x":11.545443000000205,"y":-2.666872999999896}]} />
<silkscreenpath route={[{"x":10.674629399999958,"y":-2.666872999999896},{"x":11.545443000000205,"y":2.689402800000039}]} />
<silkscreenpath route={[{"x":10.674629399999958,"y":2.689402800000039},{"x":10.674629399999958,"y":-2.666872999999896}]} />
<silkscreenpath route={[{"x":9.785629400000062,"y":-2.666872999999896},{"x":10.674629399999958,"y":2.689402800000039}]} />
<silkscreenpath route={[{"x":9.785629400000062,"y":2.689402800000039},{"x":9.785629400000062,"y":-2.666872999999896}]} />
<silkscreenpath route={[{"x":8.860332800000151,"y":-2.666872999999896},{"x":9.785629400000062,"y":2.689402800000039}]} />
<silkscreenpath route={[{"x":8.860332800000151,"y":2.689402800000039},{"x":8.860332800000151,"y":-2.666872999999896}]} />
<silkscreenpath route={[{"x":7.935061600000154,"y":2.689402800000039},{"x":7.935061600000154,"y":-2.666872999999896}]} />
<silkscreentext text="{NAME}" pcbX="4.194048mm" pcbY="4.291967mm" anchorAlignment="center" fontSize="1mm" />
<fabricationnotepath route={[{"x":5.029936600000042,"y":2.810002000000054},{"x":5.029936600000042,"y":2.569997400000034},{"x":11.979935400000159,"y":2.569997400000034},{"x":11.979935400000159,"y":-2.5500075999998444},{"x":5.029936600000042,"y":-2.5500075999998444},{"x":5.029936600000042,"y":-2.7899867999999515},{"x":12.099925000000212,"y":-2.7899867999999515},{"x":12.219914600000038,"y":-2.669997199999898},{"x":12.219914600000038,"y":2.7200098000000708},{"x":12.129922400000169,"y":2.810002000000054},{"x":5.029936600000042,"y":2.810002000000054}]} strokeWidth="0mm" isFilled hasStroke={false} />
<courtyardoutline outline={[{"x":-4.10005579999995,"y":3.4999808000001167},{"x":2.8999312000000828,"y":3.4999808000001167},{"x":2.8999312000000828,"y":-3.500006199999916},{"x":-4.10005579999995,"y":-3.500006199999916},{"x":-4.10005579999995,"y":3.4999808000001167}]} />
      </footprint>}
      cadModel={{
        objUrl: "https://modelcdn.tscircuit.com/easyeda_models/assets/C496550.obj?uuid=ae413c822842439d985318ceeb19b11f",
        stepUrl: "https://modelcdn.tscircuit.com/easyeda_models/assets/C496550.step?uuid=ae413c822842439d985318ceeb19b11f",
        pcbRotationOffset: 180,
        modelOriginPosition: { x: -0.6000622999999905, y: -0.000012699999956566899, z: -4.4500118 },
      }}
      {...props}
    />
  )
}