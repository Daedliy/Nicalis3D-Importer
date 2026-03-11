# WIP Nicalis 3D Importer v2 script for Noesis
# https://www.richwhitehouse.com/index.php?content=inc_projects.php&showproject=91
# As of writing this, latest Noesis build uses Python 3.2.1 (unfortunately...)
# https://www.python.org/downloads/release/python-321/

# --- initial noesis junk --- #

from inc_noesis import *
noesis.logPopup()
noesis.openDataViewer()

def registerNoesisTypes():
  handle = noesis.register("Nicalis 3D Data",".n3ddta")
  noesis.setHandlerTypeCheck(handle, checkExtension)
  noesis.setHandlerLoadModel(handle, parseSegments)
  handle = noesis.register("Nicalis 3D Header",".n3dhdr")
  noesis.setHandlerTypeCheck(handle, checkExtension)
  noesis.setHandlerLoadModel(handle, parseSegments)
  return 1

def checkExtension(data):
  if rapi.checkFileExists(rapi.getExtensionlessName(rapi.getInputName()) + ".n3dhdr" ) == 0:
    print("Invalid file or header is missing")
    return 0
  return 1

# --- magic bullshit i found --- #

LEVEL_DESCRIPTOR_ID = 2186838753
LEVEL_DESCRIPTOR_TYPES = [
  'PROPNODE1',
  'PROPNODE2',
  'LIGHT',
  'UNKNOWN1',
  'ANIMATION',
  'TEXTURE',
  'MATERIAL',
  'MESH',
  'UNKNOWN2',
  'SKIN',
  'ACTORNODE'
]

MESH_PROP_MAGIC = 32857 #or just call it static mesh for simplicity
MESH_PROP_STRIDE = 0x24
MESH_ACTOR_MAGIC = 33881 #and this skeletal mesh to sound like a nerd
MESH_ACTOR_STRIDE = 0x28
MESH_SUBMESH_STRIDE = 0x24

TEXTURE_PIXELFORMAT_BGR565 = 4
TEXTURE_PIXELFORMAT_ABGR4444 = 2

# --- objects --- #

class N3DHeader():
  def __init__(self,bitstream):
    print(" * Reading Header... * ")
    
    self.name = uInitString(bitstream,256)
    self.segmentCount = bitstream.readUInt()
    
    self.blockOffset = bitstream.tell() #Not part of file, here to make things easier
    print(self.segmentCount,"segments in header.")
    
  def setOffset(self,bitstream,id):
    bitstream.seek(self.blockOffset)
    for _ in range(self.segmentCount):
      if bitstream.readUInt() == id:
        bitstream.seek(-4,1)
        return 1
      else: bitstream.seek(8,1)
    else:
      return 0
  
class N3DSegment():
  def __init__(self,bsMdlHeader,bsMdlData):
    self.name = 'NONE'
    self.type = 'NONE'
    self.id = bsMdlHeader.readUInt()
    self.offset = bsMdlHeader.readUInt()
    self.size = bsMdlHeader.readUInt()
    
    bsMdlData.seek(self.offset)
    
class LevelDescriptor(N3DSegment):
  def __init__(self,bsMdlHeader,bsMdlData):
    super(). __init__(bsMdlHeader,bsMdlData)
    print(" * Reading level descriptor * ")
    self.name = uInitString(bsMdlData,256)
    self.x1, self.y1, self.z1 = [bsMdlData.readFloat()for _ in range(3)] #TODO moves the entire model, investigate later.
    self.x2, self.y2, self.z2 = [bsMdlData.readFloat()for _ in range(3)] #TODO moves the entire model, investigate later.
    self.shadowTemp    = bsMdlData.readFloat()
    self.shadowWeight  = bsMdlData.readFloat()
    self.unknownFloat1 = bsMdlData.readFloat()
    self.unknownFloat2 = bsMdlData.readFloat()
    self.typeBlockOffset = bsMdlData.tell() # not part of file, just put it here to make things easier.
    
  def getIDTypeList(self,bsMdlData,requestedType):
    typeList = []
    bsMdlData.seek(self.typeBlockOffset + LEVEL_DESCRIPTOR_TYPES.index(requestedType) * 4)
    typeListCount = bsMdlData.readUInt()
    bsMdlData.seek((len(LEVEL_DESCRIPTOR_TYPES) - 1 ) * 4,1)
    typeListOffset = bsMdlData.readUInt()
    bsMdlData.seek(self.offset + typeListOffset)
    for index in range (typeListCount):
      typeID = bsMdlData.readUInt()
      typeList.append(typeID)
    else:
      print("Found",typeListCount,requestedType,"in level descriptor.")
      return typeList
    
class PropNode(N3DSegment):
  def __init__(self, bsMdlHeader, bsMdlData):
    super().__init__(bsMdlHeader, bsMdlData)
    
    self.name = uInitString(bsMdlData,256)
    print("Reading propnode",self.name)
    self.propNodeID = bsMdlData.readUInt()
    if self.id != self.propNodeID:
      noesis.Noesis_DoException("Propnode id does not match, file is possibly corrupt.")
    self.unknownValue1 = bsMdlData.readUInt()#TODO normally 0, rarely reads as a 9 to 10 digit number
    self.unknownValue2 = bsMdlData.readUInt()#TODO normally 0, rarely reads as 9999.
    self.matrix = NoeMat44.fromBytes(bsMdlData.readBytes(0x40)).toMat43()#TODO can be used for rigid bone?
    self.bboxMin = NoeVec3.fromBytes(bsMdlData.readBytes(0x0C))#TODO investigate a way to visualize.
    self.bboxMax = NoeVec3.fromBytes(bsMdlData.readBytes(0x0C))#TODO investigate a way to visualize.
    self.unknownFloat = bsMdlData.readFloat()#TODO certain it is a float, but unsure what it does.
    self.unknownValue3 = bsMdlData.readUInt()#TODO normally 0, rarely also reads 65,70,100
    self.meshIDListCount = bsMdlData.readUInt()#TODO normally reads as 1, dont know of other values.
    self.meshIDListOffset = bsMdlData.readUInt()#Offset relative to start of this segment.
    
  def getProp(self,bsMdlHeader,bsMdlData,header):
    bsMdlData.seek(self.offset + self.meshIDListOffset)
    for _ in range(self.meshIDListCount):
      meshID = bsMdlData.readUInt()
      if header.setOffset(bsMdlHeader,meshID) == 1:
        mesh = Mesh(bsMdlHeader,bsMdlData)
        mesh.getNoeMesh(bsMdlData)
    
  def getRigidBone(self,jointList):#TODO change this later.
    rapi.rpgSetTransform(self.matrix)
    meshrootbone = NoeBone(len(jointList),self.name + "_root",self.matrix,"",None)#use length of jointlist for index 
    jointList.append(meshrootbone)
    propbone = NoeBone(len(jointList),self.name,self.matrix,self.name + "_root",None)
    jointList.append(propbone)
      
class Mesh(N3DSegment):
  def __init__(self, bsMdlHeader, bsMdlData):
    super().__init__(bsMdlHeader, bsMdlData)
    
    self.name = uInitString(bsMdlData,256)
    print("Reading mesh",self.name)
    self.unknownFloat     = bsMdlData.readFloat()#Bounding box?
    self.unknownFloat2    = bsMdlData.readFloat()#Bounding box?
    self.unknownFloat3    = bsMdlData.readFloat()#Bounding box?
    self.unknownFloat4    = bsMdlData.readFloat()#Bounding box?
    self.unknownFloat5    = bsMdlData.readFloat()#Bounding box?
    self.unknownFloat6    = bsMdlData.readFloat()#Bounding box?
    self.unknownFloat7    = bsMdlData.readFloat()#Bounding box?
    self.typeMagic        = bsMdlData.readUInt()#Either Prop or Actor
    self.submeshCount     = bsMdlData.readUInt()
    self.vertexCount      = bsMdlData.readUInt()
    self.indexCount       = bsMdlData.readUInt()
    self.submeshOffset    = bsMdlData.readUInt()
    self.indexOffset      = bsMdlData.readUInt()
    self.vertexOffset     = bsMdlData.readUInt()
    self.unknownValue1    = bsMdlData.readUInt()
    self.unknownValue2    = bsMdlData.readUInt()#Normally reads 0, could be a offset
    self.unknownValue3    = bsMdlData.readUInt()
    self.unknownValue4    = bsMdlData.readUInt()#Normally reads 0, could be a offset
    self.actorBlockOffset = bsMdlData.readUInt()#Is 0 unless mesh is actor type
    
    if self.typeMagic == MESH_PROP_MAGIC:
      self.type = 'PROP'
      self.dataStride = MESH_PROP_STRIDE
    elif self.typeMagic == MESH_ACTOR_MAGIC:
      self.type = 'ACTOR'
      self.dataStride = MESH_ACTOR_STRIDE
      
    bsMdlData.seek(self.offset + self.vertexOffset)
    self.vertexBuffer = bsMdlData.readBytes(self.vertexCount * self.dataStride)
      
  def getSubMesh(self,bsMdlData,index):
    
    bsMdlData.seek(self.offset + self.submeshOffset + MESH_SUBMESH_STRIDE* index)
    self.bboxMin = NoeVec3.fromBytes(bsMdlData.readBytes(0x0C))#TODO investigate a way to visualize.
    self.bboxMax = NoeVec3.fromBytes(bsMdlData.readBytes(0x0C))#TODO investigate a way to visualize.
    self.subMeshFaceCount = bsMdlData.readUInt()
    self.subMeshFaceOffset = bsMdlData.readUInt()
    self.materialID = bsMdlData.readUInt()
    
  def getActorData(self,bsMdlData):
    bsMdlData.seek(self.offset + self.actorBlockOffset)
    self.unknownCount = bsMdlData.readUInt() #very unsure but it has not failed yet
    self.boneWeightCount = bsMdlData.readUInt()
    self.unknownOffset1 = bsMdlData.readUInt()#very unsure but it has not failed yet
    self.boneWeightOffset1 = bsMdlData.readUInt()#very unsure but it has not failed yet
    
    bsMdlData.seek(self.offset + self.actorBlockOffset + self.unknownOffset1)
    self.unknownListOffset2 = bsMdlData.readUInt()#very unsure but it has not failed yet
    bsMdlData.seek(self.offset + self.actorBlockOffset + self.boneWeightOffset1)#whyy
    self.boneWeightOffset2 = bsMdlData.readUInt()#very unsure but it has not failed yet
    bsMdlData.seek(self.offset + self.boneWeightOffset2)
    self.boneWeightBuffer = bsMdlData.readBytes(self.boneWeightCount)
    
  def getRigidWeights(self,jointList):#Fake weights for rigid skinning.
    if len(jointList) > 0 :
      self.boneIndexBuffer = bytearray([len(jointList)-1]*self.vertexCount) 
      self.boneWeightBuffer = bytearray([1]*self.vertexCount)
      rapi.rpgBindBoneIndexBuffer(self.boneIndexBuffer, noesis.RPGEODATA_UBYTE, 1, 1)
      rapi.rpgBindBoneWeightBuffer(self.boneWeightBuffer, noesis.RPGEODATA_UBYTE, 1, 1)
    else:
      pass
      
  def getNoeMesh(self,bsMdlData):
     rapi.rpgClearBufferBinds()
     rapi.rpgBindPositionBufferOfs(self.vertexBuffer, noesis.RPGEODATA_FLOAT, self.dataStride,0)#Verts
     rapi.rpgBindColorBufferOfs(self.vertexBuffer, noesis.RPGEODATA_UBYTE, self.dataStride,0x0C,4)#Vertexcolors
     rapi.rpgBindNormalBufferOfs(self.vertexBuffer, noesis.RPGEODATA_FLOAT, self.dataStride,0x10)#Normals
     rapi.rpgBindUV1BufferOfs(self.vertexBuffer, noesis.RPGEODATA_FLOAT, self.dataStride,0x1C)#UVs
     if self.type == 'ACTOR':
       rapi.rpgBindBoneIndexBufferOfs(self.boneWeightBuffer, noesis.RPGEODATA_UBYTE, self.dataStride,0x24, 0x1)
    
     for index in range(self.submeshCount):
       submesh = self.getSubMesh(bsMdlData,index)
       bsMdlData.seek (self.offset + self.indexOffset + self.subMeshFaceOffset*2)
       self.indexBuffer = bsMdlData.readBytes(self.subMeshFaceCount*2)
       rapi.rpgCommitTriangles(self.indexBuffer,noesis.RPGEODATA_USHORT, self.subMeshFaceCount,noesis.RPGEO_TRIANGLE)
      

class Material(N3DSegment):
  def __init__(self, bsMdlHeader, bsMdlData):
    super().__init__(bsMdlHeader, bsMdlData)
    
    self.name = uInitString(bsMdlData,256)
    self.textureID      = bsMdlData.readUInt()
    print(self.textureID)
    self.unknownValue1  = bsMdlData.readUInt()
    self.unknownValue2  = bsMdlData.readUInt()
    self.unknownValue3  = bsMdlData.readUInt()
    #Floats
    self.unknownFloat1  = bsMdlData.readFloat()
    self.unknownFloat2  = bsMdlData.readFloat()
    self.unknownFloat3  = bsMdlData.readFloat()
    self.unknownFloat4  = bsMdlData.readFloat()
    self.unknownFloat5  = bsMdlData.readFloat()
    self.unknownFloat6  = bsMdlData.readFloat()
    self.unknownFloat7  = bsMdlData.readFloat()
    self.unknownFloat8  = bsMdlData.readFloat()
    self.unknownFloat9  = bsMdlData.readFloat()
    self.unknownFloat10 = bsMdlData.readFloat()
    self.unknownFloat11 = bsMdlData.readFloat()
    #Flags
    self.flagAlpha         = bsMdlData.readBits(1)#Enable texture opacity (takes priority over alphatest)
    self.flagCullBackFaces = bsMdlData.readBits(1)#Disable two sided mesh faces.
    self.flagSolid         = bsMdlData.readBits(1)#Disables translucency
    self.flagDepth         = bsMdlData.readBits(1)#Disable Ignore Z
    self.flagAlphaTest     = bsMdlData.readBits(1)#Enable binary texture opacity (alpha must be 0)
    self.flagAdditive      = bsMdlData.readBits(1)#Enable additive blending (alpha must be 1)
    self.flagSubtractive   = bsMdlData.readBits(1)#Enable subtractive blending (alpha must be 1)
    self.flagUnknown       = bsMdlData.readBits(1)#Probably some blend mode?
    
class Texture(N3DSegment):
  def __init__(self, bsMdlHeader, bsMdlData):
    super().__init__(bsMdlHeader, bsMdlData)
    
    self.name = uInitString(bsMdlData,36)
    self.width = bsMdlData.readUInt()
    self.height = bsMdlData.readUInt()
    self.pixelFormat = bsMdlData.readUInt()
    self.unknownValue1 = bsMdlData.readUInt()
    self.bufferOffset = bsMdlData.readUInt()
    
  def readBitmap(self,bsMdlData):
    bsMdlData.seek(self.offset + self.bufferOffset)
    if self.pixelFormat == TEXTURE_PIXELFORMAT_BGR565:
      self.bitmap = rapi.imageDecodeRaw(bsMdlData.readBytes(self.width*self.height*2),self.width,self.height,'b5g6r5')
    elif self.pixelFormat == TEXTURE_PIXELFORMAT_ABGR4444:
      self.bitmap = rapi.imageDecodeRaw(bsMdlData.readBytes(self.width*self.height*2),self.width,self.height,'a4b4g4r4')
    else: noesis.Noesis_DoException("Unknown pixelformat! File may be corrupt.")
  
  def appendTexture(self,textureList):
    noesisTextureFormat = noesis.NOESISTEX_RGBA32
    texture = NoeTexture(str(self.name), self.width, self.height, self.bitmap, noesisTextureFormat)
    texture.flags = noesis.NTEXFLAG_FILTER_NEAREST # TODO: Figure if there's a texture filter flag
    textureList.append(texture)
    
class N3DBone():
  def __init__(self,bitstream):
    self.name = uInitString(bitstream,44)
    self.unknownValue1 = bitstream.readUInt()#Normally reads as "4"
    self.unknownValue2 = bitstream.readUInt()#Normally reads as "0"
    self.unknownValue3 = bitstream.readUInt()#Normally reads as "15"
    self.unknownValue4 = bitstream.readInt()#Reads as a random 8 digit number, all bones share it but changes per-model (???)
    self.unknownValue5 = bitstream.readInt()#Normally reads as "1497632"
    self.matrix = (NoeMat44.fromBytes(bitstream.readBytes(0x40)).toMat43().inverse())
    self.parentIndex = bitstream.readUInt()
    
  def __repr__(self):
    return self.name
  
  def printUnknownValues(self):
      print("Bone unknown values:",self.unknownValue1,self.unknownValue2,self.unknownValue3,self.unknownValue4,self.unknownValue5)

# --- functions --- #

def uInitString(bitstream,bufferSize): #advance pointer through 0 terminated strings of determined length
  readString = bitstream.readString()
  stringLength = (len(readString))
  if (stringLength):
    bitstream.seek(bufferSize - stringLength -1, 1)
    return readString

def getBitStreams(data):
  ctx = rapi.rpgCreateContext()
  animDataBitStream,animHeaderBitStream = None,None #Optional animation files
  matAnimBitStream,camFileBitStream = None,None #Optional misc files

  #Allows you to open file from either .n3dhdr or .n3ddta from noesis
  print("Found selected file "+ rapi.getInputName())
  if rapi.checkFileExt(rapi.getInputName(),".n3ddta") == 1:
    mdlDataBitStream = NoeBitStream(data)
    headerFileName = rapi.getExtensionlessName(rapi.getInputName()) + ".n3dhdr"
    if rapi.checkFileExists(headerFileName) !=0:
      data2 = rapi.loadIntoByteArray(headerFileName)
      print("Found model header file: "+ headerFileName)
      mdlHeaderBitStream = NoeBitStream(data2)
    else:noesis.Noesis_DoException("Missing .n3dhdr file!")
  else:
    dataFileName = rapi.getExtensionlessName(rapi.getInputName()) + ".n3ddta"
    mdlHeaderBitStream = NoeBitStream(data)
    if rapi.checkFileExists(dataFileName) !=0:
      data2 = rapi.loadIntoByteArray(dataFileName)
      print("Found model data file: "+ dataFileName)
      mdlDataBitStream = NoeBitStream(data2)
    else:noesis.Noesis_DoException("Missing .n3ddta file!")

  # Read first string from header and reset pointer to 0
  mdlFileName = uInitString(mdlHeaderBitStream,256)
  print(" * Model file: '"+ mdlFileName +"' loading... * "+"\n")
  mdlHeaderBitStream.seek(0)

  #Optional files
  
  # Load animation files in \anim\ folder, this uses the filename to try and get the right one.
  animDataFileName = rapi.getDirForFilePath(rapi.getInputName()) + "anim\\anim" + mdlFileName[3:] + ".n3ddta"
  animHeaderFileName = rapi.getDirForFilePath(rapi.getInputName()) + "anim\\anim" + mdlFileName[3:] + ".n3dhdr"
  if rapi.checkFileExists(animDataFileName) !=0 and rapi.checkFileExists(animHeaderFileName) !=0:
    print("Found animation data file: " + animDataFileName + "\nFound animation header file:" + animHeaderFileName)
    data3,data4 = rapi.loadIntoByteArray(animDataFileName),rapi.loadIntoByteArray(animHeaderFileName)
    animDataBitStream,animHeaderBitStream = NoeBitStream(data3),NoeBitStream(data4)

    #Read first string from header
    animFileName = animHeaderBitStream.readString()
    print(" * Animation file: '"+ animFileName +"' loaded. * "+"\n")

  # Load plain text material animation
  matAnimFileName = rapi.getExtensionlessName(rapi.getInputName()) + ".mat" 
  if rapi.checkFileExists(matAnimFileName) !=0:
    print("Found material animation file: "+ matAnimFileName)
    data5 = rapi.loadIntoByteArray(matAnimFileName)
    matAnimBitStream = NoeBitStream(data5)
    print(" * Material animation loaded. * "+"\n")
  
  # Load plain text camera information (?????)
  camFileName = rapi.getExtensionlessName(rapi.getInputName()) + ".cam" 
  if rapi.checkFileExists(camFileName) !=0:
    print("Found camera file: "+ camFileName)
    data6 = rapi.loadIntoByteArray(camFileName)
    camFileBitStream = NoeBitStream(data6)
    print(" * Camera info loaded. * "+"\n")
    
  return mdlHeaderBitStream,mdlDataBitStream,animHeaderBitStream,animDataBitStream,matAnimBitStream,camFileBitStream
    
def parseSegments(data, modelList):
  textureList,materialList,boneList,animationList = [],[],[],[]
  bsMdlHeader,bsMdlData,bsAnimHeader,bsAnimData,bsMatAnim,bsCam = getBitStreams(data)
  header = N3DHeader(bsMdlHeader)
  header.setOffset(bsMdlHeader,LEVEL_DESCRIPTOR_ID)
  leveldesc = LevelDescriptor(bsMdlHeader,bsMdlData)
  
  #Props
  for propnodeid in leveldesc.getIDTypeList(bsMdlData,'PROPNODE1'):
    if header.setOffset(bsMdlHeader,propnodeid) == 1:
      propnode = PropNode(bsMdlHeader,bsMdlData)
      propnode.getProp(bsMdlHeader,bsMdlData,header)
          #if header.setOffset(bsMdlHeader,mesh.materialID) == 1:
            #material = Material(bsMdlHeader,bsMdlData)
            #if header.setOffset(bsMdlHeader,material.textureID) == 1:
              #texture = Texture(bsMdlHeader,bsMdlData)
              #Seems like we have everything, now we start plugging it to noesis.
              

              
        #else: print("Mesh of ID:",meshid,"not listed in header, investigate.")
    else: print("Propnode of ID:",propnodeid,"not listed in header, investigate.")
      
  constructModel(modelList,textureList,materialList,boneList,animationList)
  return 1

def constructModel(modelList,textureList,materialList,boneList,animationList):
  try:
    mdl = rapi.rpgConstructModel()
  except:
    mdl = NoeModel()
  mdl.setBones(boneList)
  mdl.setModelMaterials(NoeModelMaterials(textureList, materialList))
  mdl.setAnims(animationList)
  modelList.append(mdl)

  return modelList