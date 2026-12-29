#pragma once

// Partner collision patch: suppresses capsule push/bump collision between
// playable characters (e.g. Chris and Sheva), allowing the player to walk
// freely through their partner without getting blocked in doorways, stairwells,
// or pushed off aim. Scenery, terrain, and enemy collisions are unaffected.

void PartnerCollisionPatch_Install();
bool PartnerCollision_GetDisabled();
void PartnerCollision_SetDisabled(bool disabled);
bool PartnerCollisionPatch_IsOffHandGrabbingProp();
float PartnerCollisionPatch_GetSniperRayDistCm();
bool PartnerCollision_QueryGroundY(float x, float refY, float z, float* outGroundY);
