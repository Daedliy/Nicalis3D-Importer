//Animation Prop Node Segment

enum animFlags : u8{
    Translation = 3,
    Rotation    = 6,
    Scale       = 9
};
struct animdata{
    float ax, ay, az;
};

struct matrix44{
    float m11,m12,m13,m14,//scale_x  shear_yy shear_yz explode_x
          m21,m22,m23,m24,//shear_xy scale_y  shear_xx explode_y
          m31,m32,m33,m34,//shear_xz shear_yx scale_z  explode_z
          m41,m42,m43,m44;//move_x   move_y   move_z   size
}[[single_color]];

struct subsegmentdata{
    char subsegmentname[256];//i hate whoever kept doing this man
    float animspeed;
    float animdelay;
    u8 unknown1; //is always 12?
    animFlags;
    u16 unknown2; //is always 0?
    u16 framecount;
    u16 unknown;
    u32 animdataoff;
}[[name(subsegmentname)]];

struct animsubsegment{ 
    u32 subsegmentoff;
    subsegmentdata subsegmentData @ subsegmentoff;
    animdata animData[subsegmentData.framecount] @ subsegmentoff+subsegmentData.animdataoff;
};

struct animNodeSegment{
    char segmentName [256];
    float animspeed;//smaller values are slower
    float animdelay;//time until anim replays, larger is slower
    matrix44;
    u32 propnodeID;
    u32 subsegmentcount;
    u32 unknown;
    u32 off2subsegmentoffs;
    animsubsegment animSubsegment[subsegmentcount]@ off2subsegmentoffs;
}[[name(segmentName)]];

animNodeSegment AnimationPropNode@0x0;