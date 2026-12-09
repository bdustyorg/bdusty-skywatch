import type { ChipProps } from "@tscircuit/props"

const pinLabels = {
  pin1: ["G"],
  pin2: ["S"],
  pin3: ["D"]
} as const

export const SI2333CDS_T1_E3 = (props: ChipProps<typeof pinLabels>) => {
  return (
    <chip
      pinLabels={pinLabels}
      symbol={
        <symbol>
          <schematicpath points={[{"x":-0.4,"y":0.2},{"x":-0.4,"y":-0.2}]} strokeColor="#880000" />
          <schematicpath points={[{"x":-0.3,"y":0.28},{"x":-0.3,"y":0.12}]} strokeColor="#880000" />
          <schematicpath points={[{"x":-0.3,"y":0.06},{"x":-0.3,"y":-0.08}]} strokeColor="#880000" />
          <schematicpath points={[{"x":-0.3,"y":-0.14},{"x":-0.3,"y":-0.26}]} strokeColor="#880000" />
          <schematicpath points={[{"x":-0.3,"y":0.2},{"x":0,"y":0.2}]} strokeColor="#880000" />
          <schematicpath points={[{"x":0,"y":0.4},{"x":0,"y":-0.4}]} strokeColor="#880000" />
          <schematicpath points={[{"x":-0.3,"y":-0.2},{"x":0,"y":-0.2}]} strokeColor="#880000" />
          <schematicpath points={[{"x":-0.14,"y":0},{"x":-0.14,"y":-0.2}]} strokeColor="#880000" />
          <schematicpath points={[{"x":-0.4,"y":-0.2},{"x":-0.6,"y":-0.2}]} strokeColor="#880000" />
          <port name="pin1" pinNumber={1} aliases={["G"]} direction="left" schX={-1} schY={-0.2} schStemLength={0.4} />
          <port name="pin2" pinNumber={2} aliases={["S"]} direction="down" schX={0} schY={-0.8} schStemLength={0.4} />
          <port name="pin3" pinNumber={3} aliases={["D"]} direction="up" schX={0} schY={0.8} schStemLength={0.4} />
          <schematicpath points={[{"x":-0.3,"y":0},{"x":-0.14,"y":0},{"x":-0.22,"y":0.02}]} strokeColor="#880000" />
          <schematicpath points={[{"x":-0.14,"y":0},{"x":-0.22,"y":-0.02}]} strokeColor="#880000" />
          <schematicpath points={[{"x":-0.06,"y":0.04},{"x":0.06,"y":0.04},{"x":0,"y":-0.06},{"x":-0.06,"y":0.04}]} strokeColor="#880000" />
          <schematicpath points={[{"x":-0.06,"y":-0.06},{"x":0.06,"y":-0.06}]} strokeColor="#880000" />
          <schematiccircle center={{ x: -0.2, y: 0 }} radius={0.4} strokeWidth={0.02} color="#880000" />
          <schematictext schX={-0.42} schY={1.04} text="{NAME}" fontSize={0.2} anchor="bottom_center" />
        </symbol>
      }
      supplierPartNumbers={{
  "jlcpcb": [
    "C144846"
  ]
}}
      manufacturerPartNumber="SI2333CDS-T1-E3"
      footprint="sot23w_p1.15mm_pw0.6mm_pin1location(rightside,bottom)"
      cadModel={{
        objUrl: "https://modelcdn.tscircuit.com/easyeda_models/assets/C144846.obj?uuid=d777607a152f4f3aac9bb0d0c14ed6fd",
        stepUrl: "https://modelcdn.tscircuit.com/easyeda_models/assets/C144846.step?uuid=d777607a152f4f3aac9bb0d0c14ed6fd",
        pcbRotationOffset: 180,
        modelOriginPosition: { x: 0.00003809999999759839, y: -0.00003810000001180924, z: 0.050795 },
      }}
      {...props}
    />
  )
}