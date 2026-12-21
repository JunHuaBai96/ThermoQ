"""Complete solute trapping (TriST) from liquid-tangent intersections.

At a nominal composition C0 the liquid Gibbs energy supplies the tangent line
(binary) or tangent plane (ternary). The trapping dome is the set of
compositions where the solid Gibbs energy lies on or below that tangent:

    {G_solid <= tangent at C0}

The boundary is the intersection of the tangent with G_solid. The same-composition
T0 line, G_solid = G_liquid, is a reference curve. It does not define the dome.
"""

from trist.pipeline import parse_gui_c0, run_pandat_folder

__all__ = ['parse_gui_c0', 'run_pandat_folder']
