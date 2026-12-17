"""Raster coordinates are device-pixel centers. All reported distances use CSS px."""
import math
from PIL import Image, ImageChops, ImageDraw

DPR = 4


def difference(a, b, threshold=24):
    channels = ImageChops.difference(a, b).split()
    peak = ImageChops.lighter(channels[0], ImageChops.lighter(channels[1], channels[2]))
    return peak.point(lambda value: 255 if value >= threshold else 0)


def area(mask):
    return mask.histogram()[255]


def has(mask, p):
    x, y = (math.floor(v * DPR) for v in p)
    return 0 <= x < mask.width and 0 <= y < mask.height and bool(mask.getpixel((x, y)))


def pixels(mask):
    box = mask.getbbox()
    if not box:
        raise ValueError("Empty raster witness")
    rows = mask.crop(box)
    return [(x + box[0], y + box[1]) for y in range(rows.height)
            for x in range(rows.width) if rows.getpixel((x, y))]


def unit(start, end):
    d = math.dist(start, end)
    if d <= 1e-6:
        raise ValueError("Degenerate direction")
    return [(v-u)/d for u, v in zip(start, end)]


def dot(v, w):
    return sum(a*b for a, b in zip(v, w))


def marker_pose(mask, anchor, ref, scale):
    """Fit the known triangle to independent marker ink, allowing a full rotation."""
    box = mask.getbbox()
    if not box:
        raise ValueError("Missing marker ink")
    observed = mask.crop(box)
    count = area(observed)
    local = [(scale*(x-ref[0])*DPR, scale*(y-ref[1])*DPR) for x,y in [(0,0),(10,5),(0,10)]]
    def fit(degrees):
        angle = math.radians(degrees)
        dx, dy = math.cos(angle), math.sin(angle)
        vertices = [(anchor[0]*DPR-box[0]+dx*x-dy*y-.5,
                     anchor[1]*DPR-box[1]+dy*x+dx*y-.5) for x,y in local]
        # Include the whole candidate even where it falls outside the observed crop.
        pad = math.ceil(max(math.hypot(x,y) for x,y in local) * 2) + 3
        canvas = Image.new("L", (observed.width+2*pad, observed.height+2*pad))
        ImageDraw.Draw(canvas).polygon([(round(x+pad),round(y+pad)) for x,y in vertices], fill=255)
        middle = canvas.crop((pad,pad,pad+observed.width,pad+observed.height))
        overlap = area(ImageChops.multiply(middle, observed))
        return overlap / (area(canvas)+count-overlap)
    scores = [(fit(a), a) for a in range(0,360,5)]
    _, coarse = max(scores)
    score, angle = max((fit(a),a) for a in range(coarse-5,coarse+6))
    different = max(s for s,a in scores if abs((a-angle+180)%360-180) >= 40)
    if score < .72 or score-different < .08:
        raise ValueError(f"Ambiguous raster triangle: IoU={score:.3f}, alternative={different:.3f}")
    direction = [math.cos(math.radians(angle)), math.sin(math.radians(angle))]
    ink = [((x+.5)/DPR,(y+.5)/DPR) for x,y in pixels(mask)]
    far = max(dot(p,direction) for p in ink)
    apex = [p for p in ink if far-dot(p,direction) <= .26]
    tip = [sum(p[i] for p in apex)/len(apex) for i in (0,1)]
    return {"direction":direction,"inkTip":tip,"templateIoU":score,"alternativeIoU":different}


class Silhouette:
    def __init__(self, mask):
        self.mask = mask
        # Segment endpoints lie on device-pixel cell boundaries; the two fixtures
        # have ample white margins, so offset's wraparound never touches ink.
        self.seams = []
        for axis, shift in enumerate([(1,0),(0,1)]):
            delta = ImageChops.difference(mask, ImageChops.offset(mask, *shift))
            self.seams.append(pixels(delta))

    def signed(self, point):
        x,y = (v*DPR for v in point)
        d2 = min(min((x-i)**2+max(j-y,0,y-j-1)**2 for i,j in self.seams[0]),
                 min((y-j)**2+max(i-x,0,x-i-1)**2 for i,j in self.seams[1]))
        return math.sqrt(d2)/DPR*(-1 if has(self.mask,point) else 1)


def overlap(a,b):
    return area(ImageChops.multiply(a,b))


def exposed(points, length, visible, shaft, marker, nodes):
    longest = run = 0.
    step = length / (len(points)-1)
    prev = False
    for p in points:
        ok = has(visible,p) and has(shaft,p) and not has(marker,p) and not has(nodes,p)
        run = run + step if ok and prev else 0.
        longest = max(run,longest)
        prev = ok
    return longest
