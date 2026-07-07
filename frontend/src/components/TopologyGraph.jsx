export default function TopologyGraph({ graph }) {
  if (!graph || !graph.nodes?.length) return null;

  const { nodes, links } = graph;
  const size = 300;
  const center = size / 2;
  const radius = Math.max(70, size / 2 - 55);

  const positions = {};
  nodes.forEach((name, i) => {
    const angle = (2 * Math.PI * i) / nodes.length - Math.PI / 2;
    positions[name] = {
      x: center + radius * Math.cos(angle),
      y: center + radius * Math.sin(angle),
    };
  });

  const pointAt = (a, b, t) => ({
    x: a.x + (b.x - a.x) * t,
    y: a.y + (b.y - a.y) * t,
  });

  return (
    <div className="topology-graph">
      <h3 className="stages-title">Network Topology</h3>
      <svg viewBox={`0 0 ${size} ${size}`} className="topology-svg">
        {links.map((link, i) => {
          const a = positions[link.a];
          const b = positions[link.b];
          if (!a || !b) return null;
          const aLabelPos = pointAt(a, b, 0.24);
          const bLabelPos = pointAt(a, b, 0.76);
          const midPos = pointAt(a, b, 0.5);
          return (
            <g key={i}>
              <line x1={a.x} y1={a.y} x2={b.x} y2={b.y} className="topology-edge" />
              {link.aIface && (
                <text x={aLabelPos.x} y={aLabelPos.y - 4} textAnchor="middle" className="topology-iface-label">
                  {link.aIface}
                  {link.aLastOctet ? ` .${link.aLastOctet}` : ""}
                </text>
              )}
              {link.bIface && (
                <text x={bLabelPos.x} y={bLabelPos.y - 4} textAnchor="middle" className="topology-iface-label">
                  {link.bIface}
                  {link.bLastOctet ? ` .${link.bLastOctet}` : ""}
                </text>
              )}
              {link.subnet && (
                <text x={midPos.x} y={midPos.y - 4} textAnchor="middle" className="topology-subnet-label">
                  {link.subnet}
                </text>
              )}
            </g>
          );
        })}
        {nodes.map((name) => {
          const p = positions[name];
          return (
            <g key={name}>
              <circle cx={p.x} cy={p.y} r="18" className="topology-node" />
              <text x={p.x} y={p.y + 4} textAnchor="middle" className="topology-node-label">
                {name}
              </text>
            </g>
          );
        })}
      </svg>
    </div>
  );
}
