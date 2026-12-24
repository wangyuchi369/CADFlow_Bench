"""Fixed geometric measurements, loaded as source by the native FreeCAD worker.

Never run a submitted script. Inspect saved shapes without recompute or repair.
Ambiguous semantic selections and inconclusive tolerance comparisons stay unknown.
"""


def unknown(reason, **measurements):
    return dict(passed=None, reason=reason, **measurements)


def conjunction(items):
    if any(v is False for v in items):
        return False
    return True if all(v is True for v in items) else None


def shape_instances(doc, selector):
    """Terminal shapes only: groups recurse, Bodies own their Tip, history is skipped.

    Product selection declines unexplained hidden terminal shapes. Visibility alone
    is not a reliable classifier for hidden finished parts versus construction tools.
    Named selections include hidden results (a valid isolation/viewing choice).
    """
    excluded = set()

    def exclude(obj):
        if obj.Name in excluded:
            return
        excluded.add(obj.Name)
        for child in getattr(obj, 'Group', []):
            exclude(child)

    if selector == 'product':
        for obj in doc.Objects:
            if obj.Name == 'Context' or obj.Label == 'Context':
                exclude(obj)
        roots = list(doc.RootObjects)
    else:
        names = selector if isinstance(selector, list) else [selector]
        roots = []
        for name in names:
            matches = [o for o in doc.Objects if o.Name == name or o.Label == name]
            if len(matches) != 1:
                return None, 'Object identity is absent or ambiguous: ' + name
            roots.append(matches[0])
    result, seen = [], set()

    def shape_owner(obj):
        return hasattr(obj, 'Shape') and not (hasattr(obj, 'Group') and not obj.isDerivedFrom('PartDesign::Body'))

    def visit(obj):
        if obj.Name in seen or obj.Name in excluded:
            return
        seen.add(obj.Name)
        # Link arrays and external links need instance-specific resolution; never
        # accidentally count one linked source for several actual instances.
        if obj.isDerivedFrom('App::Link'):
            raise ValueError('Link instance binding requires semantic resolution')
        if shape_owner(obj):
            if obj.isDerivedFrom('Sketcher::SketchObject'):
                return
            if selector == 'product' and any(
                    shape_owner(parent) and not parent.isDerivedFrom('Sketcher::SketchObject')
                    for parent in obj.InList):
                return
            # Groups may contain intermediate Boolean tools; descendants consumed
            # by a final shape in this same selected group are history, not parts.
            if any(parent.Name in selected_names and shape_owner(parent)
                   for parent in obj.InList):
                return
            if selector == 'product' and not getattr(obj, 'Visibility', True):
                raise ValueError('Hidden terminal shape needs product/construction binding: ' + obj.Name)
            shape = obj.Shape.copy()
            if hasattr(obj, 'getGlobalPlacement'):
                shape.Placement = obj.getGlobalPlacement().multiply(obj.Placement.inverse()).multiply(shape.Placement)
            result.append((obj.Name, shape))
            return
        for child in getattr(obj, 'Group', []):
            visit(child)

    selected_names = set()

    def collect(obj):
        if obj.Name in selected_names:
            return
        selected_names.add(obj.Name)
        if not shape_owner(obj):
            for child in getattr(obj, 'Group', []):
                collect(child)

    for obj in roots:
        collect(obj)
    try:
        for obj in roots:
            visit(obj)
    except Exception as exc:
        return None, str(exc)
    if not result:
        return None, 'No uniquely identifiable final shape'
    if selector != 'product' and len(result) > 1:
        explicit = {o.Name for o in roots}
        if any(name not in explicit and not getattr(doc.getObject(name), 'Visibility', True)
               for name, _ in result):
            return None, 'Hidden independent member needs final-part/construction binding'
    return result, None


def geometry_check(doc, config):
    instances, reason = shape_instances(doc, config['selector'])
    if instances is None:
        return unknown(reason)
    shapes = [s for _, s in instances]
    measurements = {'objects': [n for n, _ in instances],
                    'solid_counts': [len(s.Solids) for s in shapes],
                    'valid': [not s.isNull() and s.isValid() for s in shapes]}
    results = []
    if config.get('solid_count') is not None:
        # Count physical solids; a Compound of one solid is a valid alternative.
        results.append(sum(measurements['solid_counts']) == config['solid_count'])
    if config.get('solid_only'):
        results.append(all(not s.isNull() and s.isValid() and s.isClosed()
                           and len(s.Solids) > 0 and s.Volume > 0
                           and len(s.Faces) == sum(len(t.Faces) for t in s.Solids)
                           and len(s.Edges) == len({e.hashCode() for t in s.Solids for e in t.Edges})
                           for s in shapes))
    if config.get('valid'):
        results.append(all(measurements['valid']))
    if config.get('disjoint'):
        solids = [t for s in shapes for t in s.Solids]
        overlaps = [float(a.common(b).Volume) for i, a in enumerate(solids) for b in solids[i+1:]]
        measurements['overlap_volumes_mm3'] = overlaps
        results.append(all(v <= config['volume_tolerance'] for v in overlaps))
    if 'bounds' in config:
        import Part
        # Ordinary bounds can include untrimmed spline extents. Use the saved
        # BRep directly, independent of display triangulation and mesh density.
        box = Part.makeCompound(shapes).optimalBoundingBox(False, False)
        measurements['bounds_method'] = 'optimalBoundingBox(useTriangulation=False,useShapeTolerance=False)'
        measured = {key: float(getattr(box, key)) for key in config['bounds']}
        measurements['bounds_mm'] = measured
        results.append(all(abs(measured[key] - value) <= config['length_tolerance'] + 1e-7
                           for key, value in config['bounds'].items()))
    return dict(passed=conjunction(results), **measurements)


def inspect_geometry(path, configurations):
    import FreeCAD as App
    before = set(App.listDocuments())
    try:
        doc = App.openDocument(str(path))
        result = {}
        for rid, route in configurations.items():
            try:
                result[rid] = geometry_check(doc, route['config'])
            except Exception as exc:
                result[rid] = unknown('Native measurement unavailable: ' + type(exc).__name__)
        return result
    finally:
        for name in set(App.listDocuments()) - before:
            App.closeDocument(name)
