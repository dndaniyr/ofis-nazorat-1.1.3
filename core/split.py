"""ONNX modelni ikkiga bo'lish: bir qismi videokartada, qolgani protsessorda hisoblanishi uchun."""
from . import onnx_ml_pb2 as pb

# Kodlovchining uchta chiqishi: S va M modellarda nomlari bir xil
CUT = ["/model/encoder/fpn_blocks.1/conv4/activation/Mul_output_0",
       "/model/encoder/pan_blocks.0/conv4/activation/Mul_output_0",
       "/model/encoder/pan_blocks.1/conv4/activation/Mul_output_0"]
CUT_SHAPES = [(1, 256, 80, 80), (1, 256, 40, 40), (1, 256, 20, 20)]


def load(path):
    m = pb.ModelProto()
    m.ParseFromString(path.read_bytes())
    return m


def extract(m, inputs, outputs):
    """inputs: {nom: shakl}, outputs: [nom] -> shu oraliqni hisoblaydigan alohida model (baytlarda)"""
    g = m.graph
    by_out = {o: i for i, n in enumerate(g.node) for o in n.output}
    keep, names, todo = set(), set(), list(outputs)
    while todo:
        t = todo.pop()
        if t in names or t in inputs:
            continue
        names.add(t)
        i = by_out.get(t)
        if i is not None and i not in keep:
            keep.add(i)
            todo.extend(x for x in g.node[i].input if x)
    out = pb.ModelProto(ir_version=m.ir_version)
    out.opset_import.extend(m.opset_import)
    out.graph.name = "qism"
    out.graph.node.extend(g.node[i] for i in sorted(keep))
    out.graph.initializer.extend(i for i in g.initializer if i.name in names)
    for name, shape in inputs.items():
        v = out.graph.input.add(name=name)
        v.type.tensor_type.elem_type = pb.TensorProto.FLOAT
        for d in shape:
            v.type.tensor_type.shape.dim.add(dim_value=d)
    for name in outputs:
        out.graph.output.add(name=name).type.tensor_type.elem_type = pb.TensorProto.FLOAT
    return out.SerializeToString()
