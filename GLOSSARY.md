# Glossary

## Station

A UK fuel forecourt published by the government Fuel Finder service, identified by a unique ID and described by brand, trading name and postcode.

## Watched Station

A Station the user has chosen to include in the price comparison. The user chooses these deliberately; nearness to home does not decide which stations are watched.

## Candidate List

The Stations within 5 miles of the user's Home Assistant home location, offered to the user to choose their Watched Stations from. It only widens the choice and does not affect the comparison.

## Fuel Type

The kind of fuel being compared. Only regular unleaded, published as E10, is supported, and it is not user-selectable. Premium unleaded (E5) is a different fuel type and is out of scope.

## Cheapest Station

The Watched Station with the lowest price for the chosen Fuel Type at the latest refresh.

## Cheapest Price Sensor

The one Home Assistant sensor entity the integration provides. Its state is the Cheapest Station's price, and it carries the Cheapest Station's name. It has no card of its own and is shown on any ordinary entity card.

## Error State

The Cheapest Price Sensor's state when no price can be given: either no Watched Station has a price for the chosen Fuel Type, or the Fuel Finder service cannot be reached. The state is the word "Error". How it is displayed is outside this project for now.

## Incomplete Data Warning

A second Home Assistant entity, a binary sensor, that is on whenever any Watched Station has no price for the chosen Fuel Type at the latest Refresh. It exists so the user is alerted that the Cheapest Station was chosen from incomplete data.

## Refresh

A fetch of current prices from the Fuel Finder service, made every 90 minutes.
