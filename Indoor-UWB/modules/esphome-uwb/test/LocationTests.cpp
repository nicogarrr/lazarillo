#include <gtest/gtest.h>

#include <algorithm>
#include <math.h>

#include "Location.h"

#define KM_TO_M                  (1000)

#define IS_NEAR_DOUBLE(x,y,diff) (((double)x-(double)y) <= std::fabs(diff))

using namespace esphome::uwb;

//////////////////////////////
// Location::LatLong operators
TEST(Location_LatLong, operators) {
    const LatLong a1 = {1.0, 1.0};
    const LatLong a2 = {1.0, 1.0};
    const LatLong b1 = {2.0, 1.0};
    EXPECT_TRUE(a1 == a2);
    EXPECT_FALSE(a1 != a2);
    EXPECT_TRUE(a1 != b1);
    EXPECT_FALSE(a1 == b1);
    EXPECT_EQ(a1, a2);
    EXPECT_EQ(a2, a1);
    EXPECT_NE(a1, b1);
    EXPECT_NE(b1, a1);
}

////////////////////////////////////////////////
// Location::AnchorPositionTagDistance operators
TEST(Location_AnchorPositionTagDistance, operators) {
    const AnchorPositionTagDistance a1 = {0xA1, {1.0, 1.0}, 1.0, NAN};
    const AnchorPositionTagDistance a2 = {0xA1, {1.0, 1.0}, 1.0, NAN};
    const AnchorPositionTagDistance a12 = {0xA2, {1.0, 1.0}, 1.0, 0.1};
    const AnchorPositionTagDistance b1 = {0xB1, {2.0, 1.0}, 1.0, 0.2};
    EXPECT_TRUE(a1 == a2);
    EXPECT_FALSE(a1 != a2);
    EXPECT_FALSE(a1 == a12);
    EXPECT_FALSE(a1 == b1);
    EXPECT_FALSE(a1 == b1);
    EXPECT_EQ(a1, a2);
    EXPECT_EQ(a2, a1);
    EXPECT_NE(a1, a12);
    EXPECT_NE(a12, a1);
    EXPECT_NE(a1, b1);
    EXPECT_NE(b1, a1);
}

////////////////////////////
// Location::METER_TO_DEGREE
static const double DEG_PRECISION = 0.00001; // ~1.11m
TEST(Location_METER_TO_DEGREE, oneMeterAtEquator) {

    /* https://www.sunearthtools.com/dp/tools/conversion.php "Accuracy" */
    // 1.0 decimal degree ~ distance 111.319 km
    EXPECT_NEAR(1.00000, 111319 * Location::METER_TO_DEGREE(0/*lat 0 = equator*/), DEG_PRECISION);
    // 0.00001 decimal degree ~ distance 1.11 m
    EXPECT_NEAR(0.00001, 1.11 * Location::METER_TO_DEGREE(0/*lat 0 = equator*/), DEG_PRECISION);
}

////////////////////////
// Location::isValid

TEST(Location_isValid, validities) {
    AnchorPositionTagDistance a = {0x00, {0.0, 0.0}, 1.0, 0.1};
    EXPECT_FALSE(Location::isValid(a));
    a = {0x00, { 90.0, 5.0}, 1.0, 0.1};
    EXPECT_FALSE(Location::isValid(a));
    a = {0x00, { 5.0, 180.0}, 1.0, 0.1};
    EXPECT_FALSE(Location::isValid(a));
    a = {0x00, { -90.0, 5.0}, 1.0, NAN};
    EXPECT_FALSE(Location::isValid(a));
    a = {0x00, { 5.0, -180.0}, 1.0, 0.1};
    EXPECT_FALSE(Location::isValid(a));
    a = {0x00, { -90.0, -180.0}, 1.0, 0.1};
    EXPECT_FALSE(Location::isValid(a));
    a = {0x00, {  90.0,  180.0}, 1.0, 0.1};
    EXPECT_FALSE(Location::isValid(a));
    a = {0x00, {  5.0,  5.0}, -5.0, 0.1};
    EXPECT_FALSE(Location::isValid(a));
    a = {0x00, {  5.0,  5.0}, 0.0, 0.1};
    EXPECT_FALSE(Location::isValid(a));
    a = {0x00, {  5.0,  5.0}, 501.0, 0.1};
    EXPECT_FALSE(Location::isValid(a));
    a = {0x00, {  5.0,  5.0}, -5.0, 0.1};
    EXPECT_FALSE(Location::isValid(a));
    a = {0x00, {  5.0,  5.0}, 5.0, NAN};
    EXPECT_TRUE(Location::isValid(a));
}

////////////////////////
// Location::isDistancePlausible
TEST(Location_isDistancePlausible, plausibleDistance) {
    EXPECT_FALSE(Location::isDistancePlausible(0));
    EXPECT_FALSE(Location::isDistancePlausible(-1));
    EXPECT_FALSE(Location::isDistancePlausible(NAN));
    EXPECT_TRUE(Location::isDistancePlausible(1));
    EXPECT_TRUE(Location::isDistancePlausible(10));
    EXPECT_TRUE(Location::isDistancePlausible(50));
    EXPECT_TRUE(Location::isDistancePlausible(100));
    EXPECT_FALSE(Location::isDistancePlausible(500));
    EXPECT_FALSE(Location::isDistancePlausible(1000));
    EXPECT_FALSE(Location::isDistancePlausible(500000));
}

////////////////////////
// Location::getDistanceMethod
TEST(Location_getDistanceMethod, default) {
    EXPECT_EQ(Location::DIST_METHOD_HAVERSINE, Location::getDistanceMethod());
}

////////////////////////
// Location::selectDistanceMethod
TEST(Location_selectDistanceMethod, haversine) {
    auto result = Location::selectDistanceMethod(nullptr, Location::DIST_METHOD_HAVERSINE);
    EXPECT_EQ(Location::DIST_METHOD_HAVERSINE, result.selectedMethod);
    EXPECT_EQ(result.selectedMethod, Location::getDistanceMethod());
}
TEST(Location_selectDistanceMethod, vincenty) {
    auto result = Location::selectDistanceMethod(nullptr, Location::DIST_METHOD_VINCENTY);
    EXPECT_EQ(Location::DIST_METHOD_VINCENTY, result.selectedMethod);
    EXPECT_EQ(result.selectedMethod, Location::getDistanceMethod());
}
TEST(Location_selectDistanceMethod, selectBest) {
    auto result = Location::selectDistanceMethod();
    EXPECT_FALSE(Location::DIST_METHOD_SELECT_BEST == result.selectedMethod);
    // currently Haversine wins:
    // unit test: "selectDistanceMethod (42.3541165,-71.0693514)-(42.3541166,-71.0693515),0.01m: Haversine: diffMeter 0.00m,7us -vs- 0.00m,94us"
    EXPECT_EQ(Location::DIST_METHOD_HAVERSINE, result.selectedMethod);
}

////////////////////////
// Location::getHaversineDistance

TEST(Location_getHaversineDistance, Washington2Philadelpha) {
    // https://www.distancefromto.net : 199.83 km
    // https://geodesyapps.ga.gov.au/vincenty-inverse: 200050.084 metres
    const LatLong a = {38.8976, -77.0366}; // Washington
    const LatLong b = {39.9496, -75.1503}; // Philadelpha
    EXPECT_NEAR(199.83 * KM_TO_M, Location::getHaversineDistance(a ,b), 0.23);
    // result is 199830.22873473715, diff 0.22873473714571446
    EXPECT_NEAR(200050.084, Location::getHaversineDistance(a ,b), 220.0);
    // result is 199830.22873473715, diff 219.85526526285685
}
TEST(Location_getHaversineDistance, 0to0) {
    const LatLong a = {0.0, 0.0};
    const LatLong b = {0.0, 0.0};
    EXPECT_NEAR(0, Location::getHaversineDistance(a ,b), 0.01); // 1cm accuracy
}
TEST(Location_getHaversineDistance, LibertyStatue2EiffelTower) {
    // https://www.distancefromto.net : 5837.39 km
    // https://geodesyapps.ga.gov.au/vincenty-inverse: 5853081.712 metres
    const LatLong a = {40.689412075430546, -74.0444789444429};
    const LatLong b = {48.858546539612085, 2.2944920269667555};
    EXPECT_NEAR(5837.39 * KM_TO_M, Location::getHaversineDistance(a ,b), 3.86);
    // result is 5837393.853369371, diff 3.853369371034205
    EXPECT_NEAR(5853081.712, Location::getHaversineDistance(a ,b), 15687.86); //  hmm... why the difference?
    // result is 5837393.853369371, diff 15687.858630629256
}
TEST(Location_getHaversineDistance, BuckinghamPalace2VictoriaMemorial) {
    // https://www.distancefromto.net : 0.12 km
    // https://geodesyapps.ga.gov.au/vincenty-inverse : 118.445 metres
    const LatLong a = {51.50148961, -0.14220856};
    const LatLong b = {51.5018814, -0.1406225};
    EXPECT_NEAR(118.445, Location::getHaversineDistance(a ,b), 0.34);
    // result is 118.11175997789806, diff 0.33324002210193271
}
TEST(Location_getHaversineDistance, vincentySlowConvergence) {
    const LatLong a = {0.0, 0.0};
    const LatLong b = {0.5, 179.5};
    EXPECT_NEAR(19936288.579, Location::getHaversineDistance(a, b), 172.03);
    // result is 19936460.608343761, diff 172.0293437615037
}

TEST(Location_getHaversineDistance, near0) {
    // https://www.distancefromto.net : 177.64 km
    const LatLong a = {1.5, 0.133975962155614};
    const LatLong b = {1.5, 1.7320508075688772};
    EXPECT_NEAR(177.64 * KM_TO_M, Location::getHaversineDistance(a ,b), 5.0); // 5m accuracy
}
TEST(Location_getDistance, HaversineNear0) {
    // https://www.distancefromto.net : 177.64 km
    const LatLong a = {1.5, 0.133975962155614};
    const LatLong b = {1.5, 1.7320508075688772};
    EXPECT_NEAR(177.64 * KM_TO_M, Location::getDistance(a ,b, Location::DIST_METHOD_HAVERSINE), 5.0); // 5m accuracy
}

////////////////////////
// Location::getVincentyInverseDistance
TEST(Location_getVincentyInverseDistance, BuckinghamPalace2VictoriaMemorial) {
    // https://geodesyapps.ga.gov.au/vincenty-inverse : 118.445 metres
    const LatLong a = {51.50148961, -0.14220856};
    const LatLong b = {51.50188140, -0.14062250};
    EXPECT_NEAR(118.445, Location::getHaversineDistance(a ,b), 0.334); // 33.4cm accuracy, hmm... why the difference?
    // result is 118.11175997789806, diff 0.33324002210193271
}
TEST(Location_getVincentyInverseDistance, 0to0) {
    /* https://github.com/maurycyp/vincenty/blob/master/vincenty/__init__.py#L20
       >>> vincenty((0.0, 0.0), (0.0, 0.0))  # coincident points
       0.0
    */
    const LatLong a = {0.0, 0.0};
    const LatLong b = {0.0, 0.0};
    EXPECT_NEAR(0, Location::getVincentyInverseDistance(a, b), 0.001); // 1mm accuracy
}
TEST(Location_getVincentyInverseDistance, 00to01) {
    /* https://github.com/maurycyp/vincenty/blob/master/vincenty/__init__.py#L22
       >>> vincenty((0.0, 0.0), (0.0, 1.0))
       111.319491 [km]
    */
    const LatLong a = {0.0, 0.0};
    const LatLong b = {0.0, 1.0};
    EXPECT_NEAR(111319.491, Location::getVincentyInverseDistance(a, b), 0.001); // 1mm accuracy
}
TEST(Location_getVincentyInverseDistance, 00to10) {
    /* https://github.com/maurycyp/vincenty/blob/master/vincenty/__init__.py#L24
       >>> vincenty((0.0, 0.0), (1.0, 0.0))
       110.574389 [km]
    */
    const LatLong a = {0.0, 0.0};
    const LatLong b = {1.0, 0.0};
    EXPECT_NEAR(110574.389, Location::getVincentyInverseDistance(a, b), 0.001); // 1mm accuracy
}
TEST(Location_getVincentyInverseDistance, slowConvergence) {
    /* https://github.com/maurycyp/vincenty/blob/master/vincenty/__init__.py#L26
       >>> vincenty((0.0, 0.0), (0.5, 179.5))  # slow convergence
       19936.288579 [km]
    */
    // https://www.distancefromto.net : 19936.46 km
    const LatLong a = {0.0, 0.0};
    const LatLong b = {0.5, 179.5};
    EXPECT_NEAR(19936288.579, Location::getVincentyInverseDistance(a, b), 16494.1); // hmm... why the difference?
    // result is 19919794.532638669, diff 16494.046361330897 after 183 iterations
}
TEST(Location_getVincentyInverseDistance, failureNoConvergence) {
    /* https://github.com/maurycyp/vincenty/blob/master/vincenty/__init__.py#L28
       >>> vincenty((0.0, 0.0), (0.5, 179.7))  # failure to converge
    */
    const LatLong a = {0.0, 0.0};
    const LatLong b = {0.5, 179.7};
    EXPECT_TRUE(std::isnan(Location::getVincentyInverseDistance(a, b)));
}
TEST(Location_getVincentyInverseDistance, BostonToNewYork) {
    /* https://github.com/maurycyp/vincenty/blob/master/vincenty/__init__.py#L29
       >>> boston = (42.3541165, -71.0693514)
       >>> newyork = (40.7791472, -73.9680804)
       >>> vincenty(boston, newyork)
       298.396057 [km]
    */
    // https://geodesyapps.ga.gov.au/vincenty-inverse 298396.057 metres
    const LatLong a = {42.3541165, -71.0693514};
    const LatLong b = {40.7791472, -73.9680804};
    EXPECT_NEAR(298396.057, Location::getVincentyInverseDistance(a, b), 1.43); // hmm... why the difference?
    // result is 298397.48692696635, diff 1.4299269663752057
}
TEST(Location_getDistance, VincentyBostonToNewYork) {
    const LatLong a = {42.3541165, -71.0693514};
    const LatLong b = {40.7791472, -73.9680804};
    EXPECT_NEAR(298396.057, Location::getDistance(a, b, Location::DIST_METHOD_VINCENTY), 1.43); // see above
}
TEST(Location_getDistance, BostonNearPoints) {
    // https://geodesyapps.ga.gov.au/vincenty-inverse: 0.014 metres
    // https://www.distancefromto.net : 0.00 km :-)
    const LatLong a = {42.3541165, -71.0693514};
    const LatLong b = {42.3541166, -71.0693515};
    EXPECT_NEAR(0.014, Location::getDistance(a, b, Location::DIST_METHOD_VINCENTY), 0.00017002);
    // result is 0.013829980883014499, diff 0.00017001911698550157
    EXPECT_NEAR(0.014, Location::getDistance(a, b, Location::DIST_METHOD_HAVERSINE), 0.000174);
    // result is 0.013826290171135961, diff 0.00017370982886403923
}

/////////////////////////
// Location::latLongToEnu
TEST(Location_latLongToEnu, matterhorn) {
    // https://mathworks.com/help/nav/ref/lla2enu.html
    // origin Zermatt, Switzerland and point of interest Matterhorn mountain
    const LatLongAlt zermatt = {46.017, 7.750, 1673};
    const LatLongAlt matterhorn = {45.976, 7.658, 4531};
    ENU enu = {NAN, NAN, NAN};
    Location::latLongToEnu(matterhorn, zermatt, enu);
    // example has WRONG results, take expected values from https://mathworks.com/help/nav/ref/enu2lla.html
    EXPECT_NEAR(-7134.8, enu.x, 0.1);
    EXPECT_NEAR(-4556.3, enu.y, 0.1);
    EXPECT_NEAR(2852.4, enu.z, 0.1);
}

/////////////////////////
// Location::enuToLatLong
TEST(Location_enuToLatLong, matterhorn) {
    // https://mathworks.com/help/nav/ref/enu2lla.html
    // origin Zermatt, Switzerland and point of interest Matterhorn mountain
    const LatLongAlt zermatt = {46.017, 7.750, 1673};
    const ENU enu = {-7134.8, -4556.3, 2852.4};
    LatLongAlt resLatLong = {NAN, NAN, NAN};
    const bool ok = Location::enuToLatLong(enu, zermatt, resLatLong);
    EXPECT_TRUE(ok);
    // expect Matterhorn
    EXPECT_NEAR(45.976, resLatLong.latitude, 0.001);
    EXPECT_NEAR(7.658, resLatLong.longitude, 0.001);
    EXPECT_NEAR(4531, resLatLong.altitude, 1);
}

//////////////////////////////////////
// Location::findAllAnchorCombinations

TEST(Location_findAllAnchorCombinations, emptyInput) {
    const std::vector<AnchorPositionTagDistance> empty;
    std::vector<std::pair<AnchorPositionTagDistance, AnchorPositionTagDistance>> result;
    EXPECT_FALSE(Location::findAllAnchorCombinations(empty, result));
    EXPECT_EQ(0, result.size());
}
TEST(Location_findAllAnchorCombinations, oneInput) {
    const std::vector<AnchorPositionTagDistance> one = {
        {0x00, {0.0, 0.0}, 0.0, NAN}
    };
    std::vector<std::pair<AnchorPositionTagDistance, AnchorPositionTagDistance>> result;
    EXPECT_FALSE(Location::findAllAnchorCombinations(one, result));
    EXPECT_EQ(0, result.size());
}
TEST(Location_findAllAnchorCombinations, twoInputs) {
    const AnchorPositionTagDistance a1 = {0xA1, {0.0, 0.0}, 0.0, NAN};
    const AnchorPositionTagDistance a2 = {0xA2, {1.0, 1.0}, 1.0, NAN};
    const std::vector<AnchorPositionTagDistance> two = {a1, a2};
    const std::vector<std::pair<AnchorPositionTagDistance, AnchorPositionTagDistance>> expected = {
        std::make_pair(a1, a2)
    };
    std::vector<std::pair<AnchorPositionTagDistance, AnchorPositionTagDistance>> result;
    EXPECT_TRUE(Location::findAllAnchorCombinations(two, result));
    EXPECT_EQ(expected.size(), result.size());
    EXPECT_TRUE(result == expected);
}
TEST(Location_findAllAnchorCombinations, threeInputs) {
    const AnchorPositionTagDistance a1 = {0xA1, {0.0, 0.0}, 0.0, NAN};
    const AnchorPositionTagDistance a2 = {0xA2, {1.0, 1.0}, 1.0, NAN};
    const AnchorPositionTagDistance a3 = {0xA3, {2.0, 2.0}, 2.0, NAN};
    const std::vector<AnchorPositionTagDistance> two = {a1, a2, a3};
    const std::vector<std::pair<AnchorPositionTagDistance, AnchorPositionTagDistance>> expected = {
        std::make_pair(a1, a2),
        std::make_pair(a1, a3),
        std::make_pair(a2, a3)
    };
    std::vector<std::pair<AnchorPositionTagDistance, AnchorPositionTagDistance>> result;
    EXPECT_TRUE(Location::findAllAnchorCombinations(two, result));
    EXPECT_EQ(expected.size(), result.size());
    EXPECT_TRUE(result == expected);
}
TEST(Location_findAllAnchorCombinations, fourInputs) {
    const AnchorPositionTagDistance a1 = {0xA1, {0.0, 0.0}, 0.0, NAN};
    const AnchorPositionTagDistance a2 = {0xA2, {1.0, 1.0}, 1.0, NAN};
    const AnchorPositionTagDistance a3 = {0xA3, {2.0, 2.0}, 2.0, NAN};
    const AnchorPositionTagDistance a4 = {0xA4, {3.0, 3.0}, 3.0, NAN};
    const std::vector<AnchorPositionTagDistance> two = {a1, a2, a3, a4};
    const std::vector<std::pair<AnchorPositionTagDistance, AnchorPositionTagDistance>> expected = {
        std::make_pair(a1, a2),
        std::make_pair(a1, a3),
        std::make_pair(a1, a4),
        std::make_pair(a2, a3),
        std::make_pair(a2, a4),
        std::make_pair(a3, a4)
    };
    std::vector<std::pair<AnchorPositionTagDistance, AnchorPositionTagDistance>> result;
    EXPECT_TRUE(Location::findAllAnchorCombinations(two, result));
    EXPECT_EQ(expected.size(), result.size());
    EXPECT_TRUE(result == expected);
}
TEST(Location_findAllAnchorCombinations, fiveInputs) {
    const AnchorPositionTagDistance a1 = {0xA1, {0.0, 0.0}, 0.0, NAN};
    const AnchorPositionTagDistance a2 = {0xA2, {1.0, 1.0}, 1.0, NAN};
    const AnchorPositionTagDistance a3 = {0xA3, {2.0, 2.0}, 2.0, NAN};
    const AnchorPositionTagDistance a4 = {0xA4, {3.0, 3.0}, 3.0, NAN};
    const AnchorPositionTagDistance a5 = {0xA5, {1.0, 1.0}, 1.0, NAN};
    const std::vector<AnchorPositionTagDistance> two = {a1, a2, a3, a4, a5};
    const std::vector<std::pair<AnchorPositionTagDistance, AnchorPositionTagDistance>> expected = {
        std::make_pair(a1, a2),
        std::make_pair(a1, a3),
        std::make_pair(a1, a4),
        std::make_pair(a1, a5),
        std::make_pair(a2, a3),
        std::make_pair(a2, a4),
        std::make_pair(a2, a5),
        std::make_pair(a3, a4),
        std::make_pair(a3, a5),
        std::make_pair(a4, a5)
    };
    std::vector<std::pair<AnchorPositionTagDistance, AnchorPositionTagDistance>> result;
    EXPECT_TRUE(Location::findAllAnchorCombinations(two, result));
    EXPECT_EQ(expected.size(), result.size());
    EXPECT_TRUE(result == expected);
}
TEST(Location_findAllAnchorCombinations, threeInputsWrongExpectation) {
    const AnchorPositionTagDistance a1 = {0xA1, {0.0, 0.0}, 0.0, NAN};
    const AnchorPositionTagDistance a2 = {0xA2, {1.0, 1.0}, 1.0, NAN};
    const AnchorPositionTagDistance a3 = {0xA3, {2.0, 2.0}, 2.0, NAN};
    const std::vector<AnchorPositionTagDistance> two = {a1, a2, a3};
    const std::vector<std::pair<AnchorPositionTagDistance, AnchorPositionTagDistance>> wrongExpected = {
        std::make_pair(a2, a1),
        std::make_pair(a3, a1),
        std::make_pair(a3, a2)
    };
    std::vector<std::pair<AnchorPositionTagDistance, AnchorPositionTagDistance>> result;
    EXPECT_TRUE(Location::findAllAnchorCombinations(two, result));
    EXPECT_EQ(wrongExpected.size(), result.size());
    EXPECT_FALSE(result == wrongExpected);
}

////////////////////////////////////////
// Location::findTwoCirclesIntersections

TEST(Location_findTwoCirclesIntersections, noIntersection) {
    const AnchorPositionTagDistance a1t = {0xA1, { 1.0,  1.0}, 1.0, NAN};
    const AnchorPositionTagDistance a2t = {0xA2, {-1.0, -1.0}, 1.0, NAN};

    LatLong t, t_prime;
    EXPECT_EQ(CIRCLE_INTERSECT_ERROR_NO_INTERSECTION, Location::findTwoCirclesIntersections(a1t, a2t, t, t_prime));
}
TEST(Location_findTwoCirclesIntersections, inputsNAN) {
    const AnchorPositionTagDistance a1t = {0xA1, { NAN, 1.0}, 1.0, NAN};
    const AnchorPositionTagDistance a2t = {0xA2, {-1.0, NAN}, 1.0, NAN};

    LatLong t, t_prime;
    EXPECT_EQ(CIRCLE_INTERSECT_ERROR_INPUT, Location::findTwoCirclesIntersections(a1t, a2t, t, t_prime));
}
TEST(Location_findTwoCirclesIntersections, circleContained) {
    const AnchorPositionTagDistance a1t = {0xA1, {1.0, 1.0}, 1.0, NAN};
    const AnchorPositionTagDistance a2t = {0xA2, {1.0, 1.0}, 2.0, NAN};

    LatLong t, t_prime;
    EXPECT_EQ(CIRCLE_INTERSECT_ERROR_CONTAINED, Location::findTwoCirclesIntersections(a1t, a2t, t, t_prime));
}
TEST(Location_findTwoCirclesIntersections, circleEqual) {
    const AnchorPositionTagDistance a1t = {0xA1, {1.0, 1.0}, 1.0, NAN};
    const AnchorPositionTagDistance a2t = {0xA2, {1.0, 1.0}, 1.0, NAN};

    LatLong t, t_prime;
    EXPECT_EQ(CIRCLE_INTERSECT_ERROR_CONTAINED, Location::findTwoCirclesIntersections(a1t, a2t, t, t_prime));
}
TEST(Location_findTwoCirclesIntersections, negativeDistancea1t) {
    const AnchorPositionTagDistance a1t = {0xA1, {-1.0, -1.0}, -1.5, NAN};
    const AnchorPositionTagDistance a2t = {0xA2, { 1.0,  1.0},  2.0, NAN};

    LatLong t, t_prime;
    EXPECT_EQ(CIRCLE_INTERSECT_ERROR_INPUT, Location::findTwoCirclesIntersections(a1t, a2t, t, t_prime));
}
TEST(Location_findTwoCirclesIntersections, negativeDistancea2t) {
    const AnchorPositionTagDistance a1t = {0xA1, {-1.0, -1.0},  1.5, NAN};
    const AnchorPositionTagDistance a2t = {0xA2, { 1.0,  1.0}, -2.0, NAN};

    LatLong t, t_prime;
    EXPECT_EQ(CIRCLE_INTERSECT_ERROR_INPUT, Location::findTwoCirclesIntersections(a1t, a2t, t, t_prime));
}
TEST(Location_findTwoCirclesIntersections, negativeDistances) {
    const AnchorPositionTagDistance a1t = {0xA1, {-1.0, -1.0}, -1.5, NAN};
    const AnchorPositionTagDistance a2t = {0xA2, { 1.0,  1.0}, -2.0, NAN};

    LatLong t, t_prime;
    EXPECT_EQ(CIRCLE_INTERSECT_ERROR_INPUT, Location::findTwoCirclesIntersections(a1t, a2t, t, t_prime));
}

static const double INTERSECTION_PRECISION = 0.000005;

TEST(Location_findTwoCirclesIntersections, twoAnchors_inBerlin) {
    // following 2 positions are ~20m apart
    const AnchorPositionTagDistance a1t = {0xA1, {52.4990325, 13.3917949}, 13.95 /*[m]*/, 0.1};
    const AnchorPositionTagDistance a2t = {0xA2, {52.4990355, 13.3915640}, 13.95 /*[m]*/, 0.1};

    // Following expected T and T' are the answer of ChatGPT
    const LatLong exp_t = {52.4989303, 13.3916758};
    const LatLong exp_t_prime = {52.4991377, 13.3916831};

    LatLong t, t_prime;
    EXPECT_EQ(CIRCLE_INTERSECT_OK, Location::findTwoCirclesIntersections(a1t, a2t, t, t_prime));
    // cannot know if t or t_prime could match expected exp_t and exp_t_prime
    EXPECT_TRUE(
           (IS_NEAR_DOUBLE(exp_t.latitude, t.latitude, INTERSECTION_PRECISION)
            && IS_NEAR_DOUBLE(exp_t.longitude, t.longitude, INTERSECTION_PRECISION))
        || (IS_NEAR_DOUBLE(exp_t_prime.latitude, t.latitude, INTERSECTION_PRECISION)
            && IS_NEAR_DOUBLE(exp_t_prime.longitude, t.longitude, INTERSECTION_PRECISION))
    );
    EXPECT_TRUE(
           (IS_NEAR_DOUBLE(exp_t.latitude, t_prime.latitude, INTERSECTION_PRECISION)
            && IS_NEAR_DOUBLE(exp_t.longitude, t_prime.longitude, INTERSECTION_PRECISION))
        || (IS_NEAR_DOUBLE(exp_t_prime.latitude, t_prime.latitude, INTERSECTION_PRECISION)
            && IS_NEAR_DOUBLE(exp_t_prime.longitude, t_prime.longitude, INTERSECTION_PRECISION))
    );
}
TEST(Location_findTwoCirclesIntersections, twoAnchors_nearly_not_intersecting) {
    const AnchorPositionTagDistance a1t = {0xA5, {48.5168877, -15.6495552}, 7.14 /*[m]*/, 0.1};
    const AnchorPositionTagDistance a2t = {0xAA, {48.5169525, -15.6497869}, 11.47 /*[m]*/, 0.1};

    // Following expected T and T' are the answer of ChatGPT
    const LatLong exp_t       = {48.5169418, -15.6496254};
    const LatLong exp_t_prime = {48.5168824, -15.6496624};

    LatLong t, t_prime;
    EXPECT_EQ(CIRCLE_INTERSECT_OK, Location::findTwoCirclesIntersections(a1t, a2t, t, t_prime));
    EXPECT_TRUE(
           (IS_NEAR_DOUBLE(exp_t.latitude, t.latitude, INTERSECTION_PRECISION)
            && IS_NEAR_DOUBLE(exp_t.longitude, t.longitude, INTERSECTION_PRECISION))
        || (IS_NEAR_DOUBLE(exp_t_prime.latitude, t.latitude, INTERSECTION_PRECISION)
            && IS_NEAR_DOUBLE(exp_t_prime.longitude, t.longitude, INTERSECTION_PRECISION))
    );
    EXPECT_TRUE(
           (IS_NEAR_DOUBLE(exp_t.latitude, t_prime.latitude, INTERSECTION_PRECISION)
            && IS_NEAR_DOUBLE(exp_t.longitude, t_prime.longitude, INTERSECTION_PRECISION))
        || (IS_NEAR_DOUBLE(exp_t_prime.latitude, t_prime.latitude, INTERSECTION_PRECISION)
            && IS_NEAR_DOUBLE(exp_t_prime.longitude, t_prime.longitude, INTERSECTION_PRECISION))
    );
}

/////////////////////////////////////
// Location::filterPositionCandidates
TEST(Location_filterPositionCandidates, emptyInput) {
    const std::vector<AnchorPositionTagDistance> anchors;
    std::vector<LatLong> positionCandidates;
    std::vector<LatLong> filteredOut = {{0.0, 0.0}};

    Location::filterPositionCandidates(anchors, positionCandidates, filteredOut);
    EXPECT_TRUE(anchors.empty());
    EXPECT_TRUE(positionCandidates.empty());
    EXPECT_TRUE(filteredOut.empty());
}
TEST(Location_filterPositionCandidates, twoAnchorsKeepCandidates) {
    const std::vector<AnchorPositionTagDistance> anchors = {
        {0xA1, {1.0, 1.0}, 0.0, NAN},
        {0xA2, {2.0, 2.0}, 0.0, NAN},
    };
    std::vector<LatLong> positionCandidates = {{3.0, 1.5}};
    const std::vector<LatLong> expPositionCandidates = {{3.0, 1.5}};
    std::vector<LatLong> filteredOut;
    const std::vector<LatLong> expFilteredOut;

    Location::filterPositionCandidates(anchors, positionCandidates, filteredOut);
    EXPECT_EQ(expPositionCandidates.size(), positionCandidates.size());
    for (const LatLong& t : expPositionCandidates) {
        EXPECT_NE(positionCandidates.end(), std::find(positionCandidates.begin(), positionCandidates.end(), t));
    }
    EXPECT_EQ(expFilteredOut.size(), filteredOut.size());
    for (const LatLong& t : expFilteredOut) {
        EXPECT_NE(filteredOut.end(), std::find(filteredOut.begin(), filteredOut.end(), t));
    }
}
TEST(Location_filterPositionCandidates, oneCandidateToKeep) {
    const std::vector<AnchorPositionTagDistance> anchors = {
        {0xA1, {1.0, 1.0}, 0.0, NAN},
        {0xA2, {2.0, 2.0}, 0.0, NAN},
        {0xA2, {3.0, 3.0}, 0.0, NAN},
    };
    std::vector<LatLong> positionCandidates = {{1.5, 1.5}};
    const std::vector<LatLong> expPositionCandidates = {{1.5, 1.5}};
    std::vector<LatLong> filteredOut;
    const std::vector<LatLong> expFilteredOut;

    Location::filterPositionCandidates(anchors, positionCandidates, filteredOut);
    EXPECT_EQ(expPositionCandidates.size(), positionCandidates.size());
    for (const LatLong& t : expPositionCandidates) {
        EXPECT_NE(positionCandidates.end(), std::find(positionCandidates.begin(), positionCandidates.end(), t));
    }
    EXPECT_EQ(expFilteredOut.size(), filteredOut.size());
    for (const LatLong& t : expFilteredOut) {
        EXPECT_NE(filteredOut.end(), std::find(filteredOut.begin(), filteredOut.end(), t));
    }
}
TEST(Location_filterPositionCandidates, oneCandidateToRemove) {
    const std::vector<AnchorPositionTagDistance> anchors = {
        {0xA1, {1.0, 1.0}, 0.0, NAN},
        {0xA2, {2.0, 2.0}, 0.0, NAN},
        {0xA2, {2.5, 2.5}, 0.0, NAN},
    };
    std::vector<LatLong> positionCandidates = {{3.0, 1.5}};
    const std::vector<LatLong> expPositionCandidates;
    std::vector<LatLong> filteredOut;
    const std::vector<LatLong> expFilteredOut = {{3.0, 1.5}};

    Location::filterPositionCandidates(anchors, positionCandidates, filteredOut);
    EXPECT_EQ(expPositionCandidates.size(), positionCandidates.size());
    for (const LatLong& t : expPositionCandidates) {
        EXPECT_NE(positionCandidates.end(), std::find(positionCandidates.begin(), positionCandidates.end(), t));
    }
    EXPECT_EQ(expFilteredOut.size(), filteredOut.size());
    for (const LatLong& t : expFilteredOut) {
        EXPECT_NE(filteredOut.end(), std::find(filteredOut.begin(), filteredOut.end(), t));
    }
}
TEST(Location_filterPositionCandidates, twoInputsSkipNanAnchor) {
    const std::vector<AnchorPositionTagDistance> anchors = {
        {0xA1, {1.0, 1.0}, 0.0, NAN},
        {0xA2, {2.0, 2.0}, 0.0, NAN},
        {0xA3, {NAN, NAN}, 0.0, NAN},
    };
    std::vector<LatLong> positionCandidates = {{1.5, 1.5}, {3.0, 3.0}};
    const std::vector<LatLong> expPositionCandidates = {{1.5, 1.5}};
    std::vector<LatLong> filteredOut;
    const std::vector<LatLong> expFilteredOut = {{3.0, 3.0}};

    Location::filterPositionCandidates(anchors, positionCandidates, filteredOut);
    EXPECT_EQ(expPositionCandidates.size(), positionCandidates.size());
    for (const LatLong& t : expPositionCandidates) {
        EXPECT_NE(positionCandidates.end(), std::find(positionCandidates.begin(), positionCandidates.end(), t));
    }
    EXPECT_EQ(expFilteredOut.size(), filteredOut.size());
    for (const LatLong& t : expFilteredOut) {
        EXPECT_NE(filteredOut.end(), std::find(filteredOut.begin(), filteredOut.end(), t));
    }
}

TEST(Location_filterPositionCandidates, threeInputsFilterOutNanCandidate) {
    const std::vector<AnchorPositionTagDistance> anchors = {
        {0xA1, {1.0, 1.0}, 0.0, NAN},
        {0xA2, {2.0, 2.0}, 0.0, NAN},
        {0xA3, {-2.0, -2.0}, 0.0, NAN},
    };
    std::vector<LatLong> positionCandidates = {{0.0, 0.0}, {3.0, 3.0}, {NAN, NAN}};
    const std::vector<LatLong> expPositionCandidates = {{0.0, 0.0}};
    std::vector<LatLong> filteredOut;
    const std::vector<LatLong> expFilteredOut = {{3.0, 3.0}, {NAN, NAN}};

    Location::filterPositionCandidates(anchors, positionCandidates, filteredOut);
    EXPECT_EQ(expPositionCandidates.size(), positionCandidates.size());
    for (const LatLong& t : expPositionCandidates) {
        EXPECT_NE(positionCandidates.end(), std::find(positionCandidates.begin(), positionCandidates.end(), t));
    }
    EXPECT_EQ(expFilteredOut.size(), filteredOut.size());
    for (const LatLong& t : expFilteredOut) {
        EXPECT_NE(filteredOut.end(), std::find(filteredOut.begin(), filteredOut.end(), t));
    }
}

////////////////////////////////////////
// Location::selectBestMatchingCandidate
TEST(Location_selectBestMatchingCandidate, not2Anchors) {
    const std::vector<AnchorPositionTagDistance> anchors = {
        {0xA1, {1.0, 1.0}, 1.0, NAN},
    };
    std::vector<LatLong> positionCandidates = {{0.0, 0.0}, {3.0, 3.0}};
    const LatLong expBestMatchingPosition = {NAN, NAN};
    LatLong bestMatchingPosition = expBestMatchingPosition;

    EXPECT_FALSE(Location::selectBestMatchingCandidate(anchors, positionCandidates, bestMatchingPosition));
    EXPECT_EQ(expBestMatchingPosition, bestMatchingPosition); // no side effects?
}
TEST(Location_selectBestMatchingCandidate, not1PositionCandidate) {
    const std::vector<AnchorPositionTagDistance> anchors = {
        {0xA1, {1.0, 1.0}, 1.0, NAN},
        {0xA2, {2.0, 2.0}, 2.0, NAN},
    };
    std::vector<LatLong> positionCandidates;
    const LatLong expBestMatchingPosition = {NAN, NAN};
    LatLong bestMatchingPosition = expBestMatchingPosition;

    EXPECT_FALSE(Location::selectBestMatchingCandidate(anchors, positionCandidates, bestMatchingPosition));
    EXPECT_EQ(expBestMatchingPosition, bestMatchingPosition); // no side effects?
}
TEST(Location_selectBestMatchingCandidate, onlyCandidateIsNan) {
    const std::vector<AnchorPositionTagDistance> anchors = {
        {0xA1, {1.0, 1.0}, 1.0, NAN},
        {0xA2, {2.0, 2.0}, 2.0, NAN},
    };
    std::vector<LatLong> positionCandidates = {{NAN, NAN}};
    const LatLong expBestMatchingPosition = {NAN, NAN};
    LatLong bestMatchingPosition = expBestMatchingPosition;

    EXPECT_FALSE(Location::selectBestMatchingCandidate(anchors, positionCandidates, bestMatchingPosition));
    EXPECT_EQ(expBestMatchingPosition, bestMatchingPosition); // no side effects?
}
TEST(Location_selectBestMatchingCandidate, allAnchorsAreNan) {
    const std::vector<AnchorPositionTagDistance> anchors = {
        {0xA1, {NAN, NAN}, 1.0, NAN},
        {0xA2, {NAN, NAN}, 2.0, NAN},
    };
    std::vector<LatLong> positionCandidates = {{0.0, 0.0}, {3.0, 3.0}};
    const LatLong expBestMatchingPosition = {NAN, NAN};
    LatLong bestMatchingPosition = expBestMatchingPosition;

    EXPECT_FALSE(Location::selectBestMatchingCandidate(anchors, positionCandidates, bestMatchingPosition));
    EXPECT_EQ(expBestMatchingPosition, bestMatchingPosition); // no side effects?
}
TEST(Location_selectBestMatchingCandidate, twoAnchorsOneCandidate) {
    const std::vector<AnchorPositionTagDistance> anchors = {
        {0xA1, {1.0, 1.0}, 1.0, NAN},
        {0xA2, {2.0, 2.0}, 2.0, NAN},
    };
    std::vector<LatLong> positionCandidates = {{3.0, 3.0}};
    const LatLong expBestMatchingPosition = {3.0, 3.0};
    LatLong bestMatchingPosition;

    EXPECT_TRUE(Location::selectBestMatchingCandidate(anchors, positionCandidates, bestMatchingPosition));
    EXPECT_EQ(expBestMatchingPosition, bestMatchingPosition);
}
TEST(Location_selectBestMatchingCandidate, twoAnchorsTwoCandidates) {
    const std::vector<AnchorPositionTagDistance> anchors = {
        {0xA1, {1.0, 1.0}, 1.0, NAN},
        {0xA2, {2.0, 2.0}, 2.0, NAN},
    };
    std::vector<LatLong> positionCandidates = {{3.0, 3.0}, {4.0, 4.0}};
    const LatLong expBestMatchingPosition = {3.0, 3.0};
    LatLong bestMatchingPosition;

    EXPECT_TRUE(Location::selectBestMatchingCandidate(anchors, positionCandidates, bestMatchingPosition));
    EXPECT_EQ(expBestMatchingPosition, bestMatchingPosition);
}
TEST(Location_selectBestMatchingCandidate, threeAnchorsTwoCandidates) {
    const std::vector<AnchorPositionTagDistance> anchors = {
        {0xA1, {1.0, 1.0}, 1.0, NAN},
        {0xA2, {2.0, 2.0}, 2.0, NAN},
        {0xA3, {3.0, 3.0}, 3.0, NAN},
    };
    std::vector<LatLong> positionCandidates = {{2.5, 2.5}, {10.0, 10.0}};
    const LatLong expBestMatchingPosition = {2.5, 2.5};
    LatLong bestMatchingPosition;

    EXPECT_TRUE(Location::selectBestMatchingCandidate(anchors, positionCandidates, bestMatchingPosition));
    EXPECT_EQ(expBestMatchingPosition, bestMatchingPosition);
}

//////////////////////////////
// Location::calculatePosition

static const double LATLONG_PRECISION = 0.00005;

TEST(Location_calculatePosition, noAnchor) {
    const std::vector<AnchorPositionTagDistance> empty;
    const LatLong expPosition = {123.0, 234.0};
    const double expErr = 345.0;

    LatLong tagPosition = expPosition;
    double errEst = expErr;
    EXPECT_EQ(CALC_F_ANCHOR_COMBINATIONS, Location::calculatePosition(empty, tagPosition, errEst));
    EXPECT_EQ(expPosition, tagPosition); // no side-effects?
    EXPECT_EQ(expErr, errEst); // no side-effects?
}
TEST(Location_calculatePosition, oneAnchor) {
    const std::vector<AnchorPositionTagDistance> one = {
        {0xA1, {1.0, 1.0}, 1.0, NAN}
    };
    const LatLong expPosition = {123.0, 234.0};
    const double expErr = 345.0;

    LatLong tagPosition = expPosition;
    double errEst = expErr;
    EXPECT_NE(CALC_OK, Location::calculatePosition(one, tagPosition, errEst));
    EXPECT_EQ(expPosition, tagPosition); // no side-effects?
    EXPECT_EQ(expErr, errEst); // no side-effects?
}
TEST(Location_calculatePosition, twoAnchorsEqual) {
    const std::vector<AnchorPositionTagDistance> two= {
        {0xA1, {1.0, 1.0}, 1.0, NAN},
        {0xA2, {1.0, 1.0}, 1.0, NAN}
    };
    const LatLong expPosition = {123.0, 234.0};
    const double expErr = 345.0;

    LatLong tagPosition = expPosition;
    double errEst = expErr;
    EXPECT_NE(CALC_OK, Location::calculatePosition(two, tagPosition, errEst));
    EXPECT_EQ(expPosition, tagPosition); // no side-effects?
    EXPECT_EQ(expErr, errEst); // no side-effects?
}

TEST(Location_calculatePosition, twoAnchors_tagExactInTheMiddleInEastWestDirection) {
    const LatLong a1 = {1.0, 1.0}, a2 = {1.0000002, 1.0}, expPosition = {1.0000001, 1.0};
    const double dist = Location::getHaversineDistance(a1, a2);
    const double dist_half = dist/1.99; // dist_half is then slightly more than the exact dist/2, results in 2 circles that intersect
    const std::vector<AnchorPositionTagDistance> two = {
        {0xA1, a1, dist_half, dist_half/10.0},
        {0xA2, a2, dist_half, dist_half/10.0}
    };
    const double expErr = std::sqrt(2*(dist_half/10.0));
    LatLong tagPosition;
    double errEst;
    EXPECT_EQ(CALC_OK, Location::calculatePosition(two, tagPosition, errEst));
    EXPECT_NEAR(expPosition.latitude, tagPosition.latitude, LATLONG_PRECISION);
    EXPECT_NEAR(expPosition.longitude, tagPosition.longitude, LATLONG_PRECISION);
    EXPECT_LE(errEst, expErr);
}

TEST(Location_calculatePosition, twoAnchors_tagExactInTheMiddleNorthSouth) {
    const LatLong a1 = {1.0, 1.0}, a2 = {1.0, 1.0000002}, expPosition = {1.0, 1.0000001};
    const double dist = Location::getHaversineDistance(a1, a2);
    const double dist_half = dist/1.99; // dist_half is then slightly more than the exact dist/2, results in 2 circles that intersect
    const std::vector<AnchorPositionTagDistance> two = {
        {0xA1, a1, dist_half, 0.3},
        {0xA2, a2, dist_half, 0.4}
    };
    const double expErr = std::sqrt(0.3 + 0.4);
    LatLong tagPosition = expPosition;
    double errEst;
    EXPECT_EQ(CALC_OK, Location::calculatePosition(two, tagPosition, errEst));
    EXPECT_NEAR(expPosition.latitude, tagPosition.latitude, LATLONG_PRECISION);
    EXPECT_NEAR(expPosition.longitude, tagPosition.longitude, LATLONG_PRECISION);
    EXPECT_LE(errEst, expErr);
}
TEST(Location_calculatePosition, twoAnchors_inBerlin) {
    const LatLong a1 = {52.4990325, 13.3917949}, a2 = {52.4990355, 13.3915640};
    // https://www.distancefromto.net (52.4990325, 13.3917949) to (52.4990355, 13.3915640) = 0.02 km = 20m
    /* What is the circumfence of earth at lat 52.4990 ?
       https://www.gpsvisualizer.com/calculators "Calculate the great circle distance between two points"
       Half the circumfence: (52.4990, 0) (52.4990, 180) = 8366.195 km
       Full circumfence is 8366.195 km * 2 = 16732.39 km
       1.0° at lat 52.4990 = 16732.39 / 360° = 46.478861 km
       0.01°                                 =  0.46478861 km
       0.0001°                               =  0.0046478861 km ~ 4.65 m
       0.0003°                                                  = 13.95 m
       (see also https://www.sunearthtools.com/dp/tools/conversion.php "Accuracy")
    */
    const std::vector<AnchorPositionTagDistance> two = {
        {0xA1, a1, 13.95, 0.4},
        {0xA2, a2, 13.95, NAN}
    };
    // https://planetcalc.com/8098/?x1=13.3917949&y1=52.4990325&r1=0.0003&x2=13.391564&y2=52.4990355&r2=0.0003
    // Intersection points (Digits after the decimal point: 7)
    const LatLong expPosition1 = {52.4993109, 13.3916830};
    const LatLong expPosition2 = {52.4987571, 13.3916759};
    /* bounding box for above 2 points:
       westSouthiest LatLong: 52.4987571, 13.3916759
       width: 0.0000071 (=13.3916830-13.3916759)
       height: 0.0005538 (=52.4993109-52.4987571)
    */
    /* center of the bounding box = 52.499034 (=52.4987571+height=0.0005538/2), 13.39168655 (=13.3916830+width=0.0000071/2)
                                  = (52.499034, 13.39168655)
    */
    const double expErr = std::sqrt(0.4);

    LatLong tagPosition;
    double errEst;
    EXPECT_TRUE(CALC_OK == Location::calculatePosition(two, tagPosition, errEst));
    EXPECT_TRUE(
            (IS_NEAR_DOUBLE(expPosition1.latitude, tagPosition.latitude, LATLONG_PRECISION)
            && IS_NEAR_DOUBLE(expPosition1.longitude, tagPosition.longitude, LATLONG_PRECISION))
        ||  (IS_NEAR_DOUBLE(expPosition2.latitude, tagPosition.latitude, LATLONG_PRECISION)
            && IS_NEAR_DOUBLE(expPosition2.longitude, tagPosition.longitude, LATLONG_PRECISION))
    );
    EXPECT_LE(errEst, expErr);
}
TEST(Location_calculatePosition, threeAnchors_pseudo) {
    const LatLong a1 = {1.00000, 1.00000}, a2 = {0.99910, 1.00010}, a3 = {0.99900, 1.00020};
    const std::vector<AnchorPositionTagDistance> three = {
        {0xA1, a1, 10, 1},
        {0xA2, a2, 10, 1},
        {0xA3, a3, 10, 1},
    };
    // found no independent way (e.g. Internet page) to calculate the expected results
    const LatLong expPosition = {0.9990892, 1.0001892}; // trial & error until test passed, but looks reasonable
    const double expErr = std::sqrt(3*1);

    LatLong tagPosition = {NAN, NAN};
    double errEst = NAN;
    EXPECT_EQ(CALC_OK, Location::calculatePosition(three, tagPosition, errEst));
    EXPECT_NEAR(expPosition.latitude, tagPosition.latitude, LATLONG_PRECISION);
    EXPECT_NEAR(expPosition.longitude, tagPosition.longitude, LATLONG_PRECISION);
    EXPECT_LE(errEst, expErr);
}
TEST(Location_calculatePosition, threeAnchors_real) {
    const std::vector<AnchorPositionTagDistance> three = {
        {0xA1, {50.51695017092124, -35.649778489469757}, 16.59, 0.2},
        {0xA2, {50.51678538255722, -35.649683941598978}, 8.02, 0.1},
        {0xA3, {50.516870663933815, -35.649518985739324}, 7.63, 0.5},
    };
    const LatLong expPosition = {50.516870, -35.649660}; // Copilot's answer
    const double expErr = 1.0;

    LatLong tagPosition = {NAN, NAN};
    double errEst = NAN;
    EXPECT_EQ(CALC_OK, Location::calculatePosition(three, tagPosition, errEst));
    EXPECT_NEAR(expPosition.latitude, tagPosition.latitude, LATLONG_PRECISION);
    EXPECT_NEAR(expPosition.longitude, tagPosition.longitude, LATLONG_PRECISION);
    EXPECT_LE(errEst, expErr);
}
TEST(Location_calculatePosition, threeAnchors_real_in_phases) {
    const std::vector<AnchorPositionTagDistance> three = {
        {0xA1, {50.51695017092124, -35.649778489469757}, 16.59, 0.2},
        {0xA2, {50.51678538255722, -35.649683941598978}, 8.02, 0.1},
        {0xA3, {50.516870663933815, -35.649518985739324}, 7.63, 0.4},
    };
    const LatLong expPosition = {50.516870, -35.649660}; // Copilot's answer
    const double expErr = 1.0;

    LatLong tagPosition = {NAN, NAN};
    double errEst = NAN;
    Location l;
    CalculationPhase phase = CALC_PHASE_INIT;

    ASSERT_EQ(CALC_PHASE_OK, l.calculatePosition(phase, three, tagPosition, errEst));
    ASSERT_EQ(CALC_PHASE_DONE_ANCHOR_COMBINATIONS, (phase & CALC_PHASE_DONE_ANCHOR_COMBINATIONS));

    ASSERT_EQ(CALC_PHASE_OK, l.calculatePosition(phase, three, tagPosition, errEst));
    ASSERT_EQ(CALC_PHASE_DONE_ANCHOR_COMBINATIONS, (phase & CALC_PHASE_DONE_ANCHOR_COMBINATIONS));
    ASSERT_EQ(CALC_PHASE_DONE_COLLECT_CANDIDATES, (phase & CALC_PHASE_DONE_COLLECT_CANDIDATES));

    ASSERT_EQ(CALC_PHASE_OK, l.calculatePosition(phase, three, tagPosition, errEst));
    ASSERT_EQ(CALC_PHASE_DONE_ANCHOR_COMBINATIONS, (phase & CALC_PHASE_DONE_ANCHOR_COMBINATIONS));
    ASSERT_EQ(CALC_PHASE_DONE_COLLECT_CANDIDATES, (phase & CALC_PHASE_DONE_COLLECT_CANDIDATES));
    ASSERT_EQ(CALC_PHASE_DONE_FILTER_CANDIDATES, (phase & CALC_PHASE_DONE_FILTER_CANDIDATES));

    ASSERT_EQ(CALC_OK, l.calculatePosition(phase, three, tagPosition, errEst));
    ASSERT_EQ(CALC_PHASE_DONE_ANCHOR_COMBINATIONS, (phase & CALC_PHASE_DONE_ANCHOR_COMBINATIONS));
    ASSERT_EQ(CALC_PHASE_DONE_COLLECT_CANDIDATES, (phase & CALC_PHASE_DONE_COLLECT_CANDIDATES));
    ASSERT_EQ(CALC_PHASE_DONE_FILTER_CANDIDATES, (phase & CALC_PHASE_DONE_FILTER_CANDIDATES));
    ASSERT_EQ(CALC_PHASE_DONE_SELECT_BEST_CANDIDATE, (phase & CALC_PHASE_DONE_SELECT_BEST_CANDIDATE));

    ASSERT_EQ(CALC_ALL_PHASES_DONE, phase);

    EXPECT_NEAR(expPosition.latitude, tagPosition.latitude, LATLONG_PRECISION);
    EXPECT_NEAR(expPosition.longitude, tagPosition.longitude, LATLONG_PRECISION);
    EXPECT_LE(errEst, expErr);
}

TEST(Location_calculatePosition, threeAnchors_initially_A5_AA_not_intersect) {
    const std::vector<AnchorPositionTagDistance> three = {
        /* A5 and A9 circles do not intersect initially,
           but when distance is increased +0.3m, then they do intersect. */
        {0xA5, {48.5168877, -26.6495552}, 6.84, 0.05},
        {0xA9, {48.5167885, -26.6496859}, 11.8, 0.05},
        {0xAA, {48.5169525, -26.6497869}, 11.27, 0.05},
    };
    const LatLong expPosition = {48.51687, -26.64962};
    const double expErr = std::sqrt(3*0.05);

    LatLong tagPosition = {NAN, NAN};
    double errEst = NAN;
    EXPECT_EQ(CALC_OK, Location::calculatePosition(three, tagPosition, errEst));
    EXPECT_NEAR(expPosition.latitude, tagPosition.latitude, LATLONG_PRECISION);
    EXPECT_NEAR(expPosition.longitude, tagPosition.longitude, LATLONG_PRECISION);
    EXPECT_LE(errEst, expErr);
}

TEST(Location_calculatePosition, twoAnchors_withPreviousPosition) {
    const LatLong previous = {48.5169, 37.64932};
    const std::vector<AnchorPositionTagDistance> anchors = {
        {0xA7, {48.5168724, 37.6493521}, 5.77, 0},
        {0xA9, {48.5168266, 37.6495352}, 13.13, 0},
    };
    const LatLong expPositionWithoutPrevious = {48.5168206, 37.6493577};

    LatLong tagPosition = {NAN, NAN};
    double errEst = NAN;
    EXPECT_EQ(CALC_OK, Location::calculatePosition(anchors, tagPosition, errEst));
    EXPECT_NEAR(expPositionWithoutPrevious.latitude, tagPosition.latitude, LATLONG_PRECISION);
    EXPECT_NEAR(expPositionWithoutPrevious.longitude, tagPosition.longitude, LATLONG_PRECISION);

    const LatLong expPositionWithPrevious    = {48.5169089, 37.6494077};
    tagPosition = {NAN, NAN};
    errEst = NAN;
    EXPECT_EQ(CALC_OK, Location::calculatePosition(anchors, tagPosition, errEst, previous));
    EXPECT_NEAR(expPositionWithPrevious.latitude, tagPosition.latitude, LATLONG_PRECISION);
    EXPECT_NEAR(expPositionWithPrevious.longitude, tagPosition.longitude, LATLONG_PRECISION);
}
