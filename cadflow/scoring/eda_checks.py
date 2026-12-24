"""Benchmark-owned KiCad measurements; executed with pcbnew's interpreter."""
import json
import sys


def measure_board(path):
    import pcbnew as pcb
    board = pcb.LoadBoard(str(path))
    mm = pcb.ToMM
    outline = pcb.SHAPE_POLY_SET()
    if not board.GetBoardPolygonOutlines(outline) or outline.OutlineCount() == 0:
        raise ValueError('Native board outline cannot be resolved')
    # Edge drawing bounds include stroke width; the manufactured outline does not.
    box = outline.BBox()
    cutouts = []
    for i in range(outline.OutlineCount()):
        for j in range(outline.HoleCount(i)):
            bb = outline.CHole(i, j).BBox()
            cutouts.append([mm(bb.GetX()), mm(bb.GetY()), mm(bb.GetRight()), mm(bb.GetBottom())])
    holes = []
    for footprint in board.GetFootprints():
        for pad in footprint.Pads():
            drill = pad.GetDrillSize()
            if drill.x > 0 and drill.y > 0:
                point = pad.GetPosition()
                holes.append(dict(reference=footprint.GetReference(), pad=pad.GetNumber(),
                                  x=mm(point.x), y=mm(point.y), dx=mm(drill.x), dy=mm(drill.y)))
    # A circular board cutout is also a legitimate drilled mounting aperture.
    for item in board.GetDrawings():
        if item.GetLayer() == pcb.Edge_Cuts and item.GetShape() == pcb.SHAPE_T_CIRCLE:
            point = item.GetCenter()
            holes.append(dict(reference='Edge.Cuts', pad='', x=mm(point.x), y=mm(point.y),
                              dx=2 * mm(item.GetRadius()), dy=2 * mm(item.GetRadius())))
    return dict(version=pcb.GetBuildVersion(), width=mm(box.GetWidth()), height=mm(box.GetHeight()),
                copper_layers=board.GetCopperLayerCount(),
                thickness=mm(board.GetDesignSettings().GetBoardThickness()), holes=holes, cutouts=cutouts)


if __name__ == '__main__':
    from pathlib import Path
    Path(sys.argv[2]).write_text(json.dumps(measure_board(sys.argv[1])))
