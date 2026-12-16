; Build the Virtuoso views from the same circuit definition used by Spectre.

load("circuit_data.il")

procedure(sramPosition(x y)
  list(x y)
)

procedure(sramTerminalPosition(inst name)
  let((term fig)
    term = dbFindTermByName(inst~>master name)
    unless(term error("No terminal %s on %s\n" name inst~>master~>cellName))
    fig = car(car(term~>pins)~>figs)
    dbTransformPoint(centerBox(fig~>bBox) inst~>transform)
  )
)

procedure(sramStub(cv start finish net justification)
  let((wire)
    wire = schCreateWire(cv "draw" "direct" list(start finish) 0.0625 0.0625 0)
    unless(wire error("Could not create %s wire from %L to %L\n" net start finish))
    schCreateWireLabel(cv car(wire) finish net justification "R0" "stick" 0.0625 nil)
  )
)

procedure(sramSymbol(cellName pins)
  let((cv leftMaster rightMaster left right rows top bottom x y rightP pinObj)
    cv = dbOpenCellViewByType("SRAM" cellName "symbol" "schematicSymbol" "w")
    unless(cv error("Could not open %s/symbol\n" cellName))
    leftMaster = dbOpenCellViewByType("basic" "actHiInp" "symbol" "" "r")
    rightMaster = dbOpenCellViewByType("basic" "actHiOut" "symbol" "" "r")
    left = right = 0
    rows = max(length(setof(pin pins cadr(pin)!="output")) length(setof(pin pins cadr(pin)=="output")))
    top = 0.25
    bottom = -0.25 * rows
    dbCreateRect(cv list("device" "drawing") list(list(-0.75 bottom) list(0.75 top)))
    dbCreateRect(cv list("instance" "drawing") list(list(-1.06 bottom-0.06) list(1.06 top+0.06)))
    dbCreateLabel(cv list("device" "drawing") list(0 top+0.12) cellName "lowerCenter" "R0" "stick" 0.105)
    foreach(pin pins
      rightP = cadr(pin)=="output"
      if(rightP then
        x=1.0 y=-0.25*right right=right+1
      else
        x=-1.0 y=-0.25*left left=left+1
      )
      pinObj=schCreateSymbolPin(cv if(rightP then rightMaster else leftMaster) car(pin) cadr(pin) list(x y) "R0")
      unless(pinObj error("Could not create symbol pin %s:%s\n" cellName car(pin)))
      dbCreateLabel(cv list("device" "drawing") list(if(rightP then 0.68 else -0.68) y)
        car(pin) if(rightP then "centerRight" else "centerLeft") "R0" "stick" 0.072)
    )
    dbSave(cv)
    dbClose(cv)
  )
)

procedure(sramSchematic(cellName pins devices)
  let((cv pinMasters mosP mosN index x y master defNames mosPp termNetPairs
        start finish dir inst kind w l p pinMaster lead columns xStep yStep customNets result)
    cv = dbOpenCellViewByType("SRAM" cellName "schematic" "schematic" "w")
    unless(cv error("Could not open %s/schematic\n" cellName))
    pinMasters = makeTable("sramPinMasters" nil)
    foreach(pair list(list("input" "ipin") list("output" "opin") list("inputOutput" "iopin"))
      pinMasters[car(pair)] = dbOpenCellViewByType("basic" cadr(pair) "symbol" "" "r")
    )
    mosP = dbOpenCellViewByType("gpdk045" "pmos1v" "symbol" "" "r")
    mosN = dbOpenCellViewByType("gpdk045" "nmos1v" "symbol" "" "r")
    index = 0
    foreach(p pins
      pinMaster = pinMasters[cadr(p)]
      x = 1.0 + 2.0 * mod(index 7)
      y = 1.0 + 0.75 * quotient(index 7)
      schCreatePin(cv pinMaster car(p) cadr(p) nil list(x y) "R0")
      dir = if(cadr(p)=="output" then -1 else 1)
      sramStub(cv list(x y) list(x+dir*0.375 y) car(p) if(dir<0 then "lowerRight" else "lowerLeft"))
      index = index + 1
    )
    customNets = exists(dev devices length(dev)==3)
    columns = if(customNets then 4 else 6)
    xStep = if(customNets then 4.0 else 2.375)
    yStep = if(customNets then 4.0 else 1.0)
    index = 0
    foreach(dev devices
      kind = cadr(dev)
      mosPp = member(kind list("n" "p"))
      x = 1.25 + xStep * mod(index columns)
      y = -0.875 - yStep * quotient(index columns)
      if(mosPp then
        master = if(kind=="p" then mosP else mosN)
        defNames = list("D" "G" "S" "B")
      else
        master = dbOpenCellViewByType("SRAM" kind "symbol" "" "r")
        defNames = car(setof(c sramCircuitData car(c)==kind))
        defNames = foreach(mapcar pin cadr(defNames) car(pin))
      )
      inst = dbCreateInst(cv master car(dev) list(x y) "R0")
      unless(inst error("Could not place %s/%s\n" cellName car(dev)))
      when(mosPp
        w = nth(3 dev)
        l = nth(4 dev)
        dbReplaceProp(inst "w" "string" sprintf(nil "%dn" w))
        dbReplaceProp(inst "fw" "string" sprintf(nil "%dn" w))
        dbReplaceProp(inst "l" "string" sprintf(nil "%dn" l))
      )
      foreach((term net) defNames caddr(dev)
        start = sramTerminalPosition(inst term)
        dir = if(xCoord(start)<=x then -1 else 1)
        lead = if(mosPp then 0.3125 else 0.5)
        finish = list(xCoord(start)+dir*lead yCoord(start))
        sramStub(cv start finish net if(dir<0 then "lowerRight" else "lowerLeft"))
      )
      index = index + 1
    )
    result = schCheck(cv)
    dbSave(cv)
    printf("SRAM_SCHEMATIC %s %d instances %d nets check=%L\n" cellName length(cv~>instances) length(cv~>nets) result)
    dbClose(cv)
  )
)

foreach(data sramCircuitData
  sramSymbol(car(data) cadr(data))
  sramSchematic(car(data) cadr(data) caddr(data))
)
printf("SRAM_SCHEMATICS_COMPLETE\n")
exit()
