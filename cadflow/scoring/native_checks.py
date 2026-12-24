"""Benchmark-owned native operations, executed in FreeCAD's interpreter.

The caller supplies a disposable copy. No repair, recompute, visibility change,
parameter edit, or save is allowed: this probe measures the saved submission.
"""


def inspect_freecad(path):
    import FreeCAD as App

    before = set(App.listDocuments())
    try:
        try:
            doc = App.openDocument(str(path))
        except Exception as exc:
            # A native reader failure is distinct from an unavailable RPC/server.
            return {'opened': None, 'reason': 'Native reader exception: '+type(exc).__name__}
        if doc is None:
            return {'opened': None, 'reason': 'Native reader returned no document'}
        result = {'opened': True, 'objects': len(doc.Objects), 'version': App.Version()}
        # Minimum geometric content only. Any naming, visibility, representation
        # or semantic role is allowed; completion of the intended design is a
        # separate obligation. Unresolved links/read errors are not empty models.
        visible_geometry=[];uncertain=[]
        for obj in doc.Objects:
            try:
                if obj.isDerivedFrom('App::Link'):
                    uncertain.append(obj.Name)
                if hasattr(obj,'Shape'):
                    s=obj.Shape
                    if not s.isNull() and len(s.Faces)>0:
                        visible_geometry.append(obj.Name)
                elif hasattr(obj,'Mesh') and obj.Mesh.CountFacets:
                    uncertain.append(obj.Name)
            except Exception:
                uncertain.append(obj.Name)
        result['nonempty'] = True if visible_geometry else None if uncertain else False
        result['geometric_objects'] = visible_geometry
        result['unresolved_geometric_objects'] = uncertain
        result['nonempty_scope'] = 'At least one readable saved BRep surface.'
        return result
    finally:
        for name in set(App.listDocuments()) - before:
            App.closeDocument(name)
