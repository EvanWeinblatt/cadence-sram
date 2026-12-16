; Hierarchical gpdk045 physical implementation. Coordinates are in microns.
; Each hierarchy level uses a different pair of orthogonal routing layers.

load("circuit_data.il")
sramLayoutLevel = makeTable("sramLayoutLevel" nil)
sramTech = techGetTechFile(ddGetObj("SRAM"))

procedure(sramRound(x)
  0.005 * round(x / 0.005)
)

procedure(sramMetal(n)
  sprintf(nil "Metal%d" n)
)

procedure(sramRect(cv layer x0 y0 x1 y1)
  dbCreateRect(cv list(layer "drawing")
    list(list(sramRound(min(x0 x1)) sramRound(min(y0 y1)))
         list(sramRound(max(x0 x1)) sramRound(max(y0 y1)))))
)

procedure(sramVia(cv name x y)
  let((definition via)
    definition = techFindViaDefByName(sramTech name)
    unless(definition error("Missing gpdk045 via %s\n" name))
    via = dbCreateVia(cv definition list(sramRound(x) sramRound(y)) "R0" nil)
    unless(via error("Could not create %s at %L\n" name list(x y)))
    via
  )
)

procedure(sramConnectLayers(cv low high x y)
  for(level low high-1
    sramVia(cv sprintf(nil "M%d_M%d" level+1 level) x y)
    sramRect(cv sramMetal(level) x-0.08 y-0.08 x+0.08 y+0.08)
    sramRect(cv sramMetal(level+1) x-0.08 y-0.08 x+0.08 y+0.08)
  )
)

procedure(sramShape(inst terminal layer upper)
  let((term best box)
    term = dbFindTermByName(inst~>master terminal)
    unless(term error("No layout terminal %s on %s\n" terminal inst~>name))
    foreach(pin term~>pins
      foreach(fig pin~>figs
        when(car(fig~>lpp)==layer
          box = dbTransformBBox(fig~>bBox inst~>transform)
          when(!best || (upper && yCoord(centerBox(box))>yCoord(centerBox(best)))
            best=box
          )
        )
      )
    )
    unless(best error("Missing %s metal on %s terminal %s\n" layer inst~>name terminal))
    best
  )
)

procedure(sramRoutesAdd(routes name x y layer)
  routes[name] = cons(list(sramRound(x) sramRound(y) layer) routes[name])
)

procedure(sramPlaceMos(cv routes dev x y)
  let((master inst params width len sourceBox drainBox gateBox sx sy dx dy gx gy bx by ax)
    width = nth(3 dev) * 1e-9
    len = nth(4 dev) * 1e-9
    master = dbOpenCellViewByType("gpdk045" if(cadr(dev)=="p" then "pmos1v" else "nmos1v") "layout" "" "r")
    params = list(list("fw" "float" width) list("l" "float" len))
    inst = dbCreateParamInst(cv master car(dev) list(x y) "R0" 1 params)
    unless(inst error("Cannot place MOS %s\n" car(dev)))
    sourceBox = sramShape(inst "S" "Metal1" nil)
    drainBox = sramShape(inst "D" "Metal1" nil)
    gateBox = sramShape(inst "G" "Poly" t)
    sx = sramRound(xCoord(centerBox(sourceBox))-0.25)
    sy = sramRound(yCoord(centerBox(sourceBox)))
    dx = sramRound(xCoord(centerBox(drainBox))+0.25)
    dy = sramRound(yCoord(centerBox(drainBox)))
    gx = sramRound(xCoord(centerBox(gateBox)))
    gy = sramRound(yCoord(cadr(gateBox))+0.175)
    bx = sramRound(dx+0.39)
    by = dy
    sramRect(cv "Metal1" sx-0.045 sy-0.045 xCoord(centerBox(sourceBox)) sy+0.045)
    sramRect(cv "Metal1" xCoord(centerBox(drainBox)) dy-0.045 dx+0.045 dy+0.045)
    sramRect(cv "Poly" xCoord(car(gateBox)) yCoord(car(gateBox)) xCoord(cadr(gateBox)) gy+0.015)
    sramVia(cv "M1_PO" gx gy)
    sramRect(cv "Oxide" bx-0.10 by-0.10 bx+0.10 by+0.10)
    if(cadr(dev)=="p" then
      sramVia(cv "M1_NWELL" bx by)
      sramRect(cv "Nimp" bx-0.18 by-0.18 bx+0.18 by+0.18)
      sramRect(cv "Nwell" x-0.25 min(y-0.17 by-0.23) bx+0.27 max(y+nth(3 dev)*0.001+0.17 by+0.23))
    else
      sramVia(cv "M1_PSUB" bx by)
      sramRect(cv "Pimp" bx-0.18 by-0.18 bx+0.18 by+0.18)
    )
    sramRoutesAdd(routes nth(0 caddr(dev)) dx dy 1)
    sramRoutesAdd(routes nth(1 caddr(dev)) gx gy 1)
    sramRoutesAdd(routes nth(2 caddr(dev)) sx sy 1)
    sramRoutesAdd(routes nth(3 caddr(dev)) bx by 1)
    list(sramRound(bx+0.84) max(gy+0.07 yCoord(cadr(inst~>bBox))+0.14))
  )
)

procedure(sramPlaceBlock(cv routes dev x yBase)
  let((kind child childBox inst childData pinNames childPin port point release)
    kind = cadr(dev)
    child = dbOpenCellViewByType("SRAM" kind "layout" "" "r")
    unless(child error("Expected placed layout for %s\n" kind))
    childBox = child~>bBox
    release = list(sramRound(x-xCoord(car(childBox))) sramRound(yBase-yCoord(car(childBox))))
    inst = dbCreateInst(cv child car(dev) release "R0")
    childData = car(setof(d sramCircuitData car(d)==kind))
    pinNames = foreach(mapcar p cadr(childData) car(p))
    foreach((name net) pinNames caddr(dev)
      childPin = sramShape(inst name sramMetal(sramLayoutLevel[kind]) nil)
      point = centerBox(childPin)
      sramRoutesAdd(routes net xCoord(point) yCoord(point) sramLayoutLevel[kind])
    )
    list(sramRound(xCoord(cadr(inst~>bBox))+0.68) yCoord(cadr(inst~>bBox)))
  )
)

procedure(sramPackedBlock(cv routes dev rows tracks)
  let((kind child bounds level relative candidate bestX bestRow testX minTrackSpacing result)
    kind=cadr(dev)
    child=dbOpenCellViewByType("SRAM" kind "layout" "" "r")
    bounds=child~>bBox
    level=sramLayoutLevel[kind]
    relative=foreach(mapcar term child~>terminals
      xCoord(centerBox(car(car(term~>pins)~>figs)~>bBox))-xCoord(car(bounds)))
    minTrackSpacing=0.325
    bestX=nil
    for(row 0 2
      testX=rows[row]
      while(exists(pinX relative exists(oldX tracks abs(testX+pinX-oldX)<minTrackSpacing))
        testX=sramRound(testX+0.18)
      )
      when(!bestX || testX<bestX bestX=testX bestRow=row)
    )
    result=sramPlaceBlock(cv routes dev bestX 0.20+bestRow*12.0)
    rows[bestRow]=car(result)
    foreach(pinX relative tracks=cons(bestX+pinX tracks))
    list(car(result) cadr(result) tracks)
  )
)

procedure(sramPort(cv name direction metal x y)
  let((net term fig)
    net = dbMakeNet(cv name)
    term = dbCreateTerm(net name direction)
    ; Drawing metal is used by the extractor. The separate pin marker names it.
    sramRect(cv metal x-0.08 y-0.08 x+0.08 y+0.08)
    fig = dbCreateRect(cv list(metal "pin") list(list(x-0.07 y-0.07) list(x+0.07 y+0.07)))
    dbCreatePin(net fig name term)
    dbCreateLabel(cv list(metal "label") list(x y) name "centerCenter" "R0" "stick" 0.075)
  )
)

procedure(sramLayout(name pins devices)
  let((cv routes x yMax result level direction names n k hx hy high bound portIndex ports rows tracks
        points xLow xHigh start bBox width height)
    level = 2
    foreach(dev devices
      when(length(dev)==3 level=max(level 2+sramLayoutLevel[cadr(dev)]))
    )
    sramLayoutLevel[name] = level
    cv = dbOpenCellViewByType("SRAM" name "layout" "maskLayout" "w")
    unless(cv error("Could not open layout view %s\n" name))
    routes = makeTable("sramRoutes" nil)
    x = 0.55
    yMax = 0.0
    rows=makeTable("placementRows" 0.55)
    tracks=nil
    foreach(dev devices
      cond(
        (name=="sram_2x6"
          result=sramPackedBlock(cv routes dev rows tracks)
          tracks=caddr(result)
          x=max(x car(result)))
        (length(dev)==3 result=sramPlaceBlock(cv routes dev x 0.20) x=car(result))
        (t result=sramPlaceMos(cv routes dev x 0.25) x=car(result))
      )
      yMax = max(yMax cadr(result))
    )
    names = sort(routes~>? 'alphalessp)
    ports = makeTable("sramPorts" nil)
    portIndex = 0
    foreach(pin pins
      ports[car(pin)] = list(sramRound(x+0.20+portIndex*0.36) cadr(pin))
      portIndex = portIndex+1
      unless(member(car(pin) names) names=append(names list(car(pin))))
    )
    hx = sramMetal(level)
    hy = sramMetal(level+1)
    high = sramRound(yMax + 0.40 + length(names)*0.31 + 0.22)
    k = 0
    foreach(n names
      y = sramRound(yMax + 0.40 + k*0.31)
      points = routes[n]
      when(ports[n]
        x = car(ports[n])
        direction = cadr(ports[n])
        sramPort(cv n direction hx x high)
        points = cons(list(x high level) points)
      )
      xLow = xHigh = car(car(points))
      foreach(p points
        x = car(p)
        start = cadr(p)
        sramConnectLayers(cv caddr(p) level x start)
        sramRect(cv hx x-0.065 min(start y)-0.065 x+0.065 max(start y)+0.065)
        sramConnectLayers(cv level level+1 x y)
        xLow = min(xLow x)
        xHigh = max(xHigh x)
      )
      sramRect(cv hy xLow-0.065 y-0.065 xHigh+0.065 y+0.065)
      k = k+1
    )
    dbSave(cv)
    bBox = cv~>bBox
    width = xCoord(cadr(bBox)) - xCoord(car(bBox))
    height = yCoord(cadr(bBox)) - yCoord(car(bBox))
    printf("SRAM_LAYOUT %s instances=%d width=%.3f height=%.3f area=%.3f level=%d\n"
      name length(cv~>instances) width height width*height level)
    dbClose(cv)
  )
)

foreach(data sramCircuitData
  sramLayout(car(data) cadr(data) caddr(data))
)
printf("SRAM_LAYOUTS_COMPLETE\n")
exit()
