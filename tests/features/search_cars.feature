Feature: Search the EV Shop stock
  As a buyer looking for a used electric car
  I want to filter the EV Shop stock on price, brand, battery and distance
  So that I only look at cars that fit my budget and needs

  Background:
    Given the EV Shop site with its saved pages

  Scenario: All cars on the site
    When I search with no filters
    Then I get 23 cars
    And the cars are sorted by price
    And the "Wij zoeken jouw auto!" service page is not a car

  Scenario: Price filter is applied by the site and checked again locally
    When I search with price_max 35000
    Then every car costs at most 35000 euro
    And the site was asked for max_price_incl 35000

  Scenario: Brand and model filters
    When I search with brand "Tesla" and model "Model 3"
    Then every car title contains "Model 3"
    And every car brand is "Tesla"

  Scenario: Battery capacity filter
    When I search with battery_kwh_min 75
    Then every car has a battery of at least 75 kWh

  Scenario: Facts from the description are added
    When I search with brand "BMW" and model "i4 eDrive40"
    Then car 19324 has a state of health of 96.4 percent
    And car 19324 was first registered in "2022-06"

  Scenario: Distance to the one showroom
    When I search near postcode "2800" within 50 km
    Then every car is 25.6 km away
    And the result names the showroom in "Dendermonde"

  Scenario: The showroom is outside the radius
    When I search near postcode "8000" within 20 km
    Then I get 0 cars
    And the note says "outside 20"

  Scenario: Year filter reads the car page when the description has no date
    When I search with brand "BYD" and year_min 2020
    Then I get 1 cars
    And car 9119 has year 2026 from "'Bouwjaar' on the car page"

  Scenario: Reservation status on request
    When I search with brand "BYD" and include_details
    Then car 9119 is reserved

  Scenario: The car-page budget is respected
    Given the car-page budget is 1
    When I search with year_min 2000
    Then at most 1 car page was read
    And the result lists cars that were not checked

  Scenario: A listed capacity that is really the state of health is flagged
    Given the site lists "96.4 kWh" as the battery of car "bmw-i4-edrive40"
    When I search with brand "BMW" and model "i4 eDrive40"
    Then car 19324 has a battery capacity note

  Scenario: A car without a public price is marked as price on request
    Given the site shows price 0 for the Polestar 2 Standard Range
    When I search with no filters
    Then car 20035 is marked as price on request
    And the cars are sorted by price

  Scenario: Price filters leave out cars with the price on request
    Given the site shows price 0 for the Polestar 2 Standard Range
    When I search with price_max 35000
    Then car 20035 is not in the result
    And the result says price filters leave out cars with the price on request

  Scenario: Representative order listings are marked
    When I search with brand "BYD" and model "Han"
    Then car 9119 is marked as a representative listing
    And no car page was read
