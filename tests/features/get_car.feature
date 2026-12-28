Feature: Details of one car
  As a buyer
  I want the equipment, battery health, warranty and status of one car
  So that I can judge it before driving to Dendermonde

  Background:
    Given the EV Shop site with its saved pages

  Scenario Outline: Details by id, slug or URL
    When I ask for car "<ref>"
    Then I get car 19324 "BMW i4 eDrive40" for 34995 euro
    And the battery is 83.9 kWh with a state of health of 96.4 percent
    And the warranty is 12 months

    Examples:
      | ref                                          |
      | 19324                                        |
      | bmw-i4-edrive40                              |
      | https://evshop.be/product/bmw-i4-edrive40/   |
      | evshop.be/product/bmw-i4-edrive40            |
      | https://evshop.be/?p=19324                   |

  Scenario: Equipment flags with their source
    When I ask for car "19852"
    Then flag "heat_pump" is true from the "description"
    And flag "tow_hitch" is true from the "options"
    And flag "camera_360" is true from the "options"

  Scenario: Unknown equipment stays unknown
    When I ask for car "20035"
    Then flag "heat_pump" is unknown

  Scenario: A tow hitch that is only prepared
    When I ask for car "19646"
    Then flag "tow_hitch" is unknown with a note "prepared"
    And the expected availability is month 1 of 2027

  Scenario: Reserved car, price excl. VAT and a representative listing
    When I ask for car "9119"
    Then the car is reserved
    And the price excl. VAT is 45445 euro
    And the listing is marked as representative

  Scenario: Contact and reservation links
    When I ask for car "19324"
    Then the contact phone is "+32 52 86 04 57"
    And the reserve link ends with "?id=19324"

  Scenario: A page that is not a car
    When I ask for car "some-other-page" expecting an error
    Then the error mentions "not found"

  Scenario: A sold car
    When I ask for car "99999" expecting an error
    Then the error mentions "probably sold"

  Scenario: Another host is refused
    When I ask for car "https://example.com/product/bmw-i4-edrive40/" expecting an error
    Then the error mentions "evshop.be"

  Scenario: Site errors are passed on
    Given the site answers "HTTP 500 for /product/bmw-i4-edrive40/"
    When I ask for car "19324" expecting an error
    Then the error mentions "HTTP 500"

  Scenario: A capacity that is really the state of health is flagged
    Given the site lists "96.4 kWh" as the battery of car "bmw-i4-edrive40"
    When I ask for car "19324"
    Then the battery capacity has a note

  Scenario: A car without a public price
    Given the site shows price 0 for the Polestar 2 Standard Range
    When I ask for car "20035"
    Then the car is marked as price on request
