import os
from datetime import datetime, timedelta, timezone

import numpy as np
import pytest
import sqlalchemy
from geoalchemy2.shape import from_shape
from shapely import Point
from eflips.model import create_engine
from sqlalchemy.orm import Session

from eflips.model import (
    Area,
    AreaType,
    AssocPlanProcess,
    AssocRouteStation,
    Base,
    BatteryType,
    Depot,
    EnergySource,
    Event,
    EventType,
    Line,
    Plan,
    Process,
    Rotation,
    Route,
    Scenario,
    setup_database,
    Station,
    StopTime,
    Trip,
    TripType,
    Vehicle,
    VehicleClass,
    VehicleType,
    ConsistencyWarning,
)
from eflips.model.general import (
    AssocVehicleTypeVehicleClass,
    ConsumptionLut,
    Temperatures,
)


class TestGeneral:
    @pytest.fixture()
    def scenario(self, session):
        """
        Creates a scenario
        :param session: An SQLAlchemy Session with the eflips-model schema
        :return: A :class:`Scenario` object
        """
        scenario = Scenario(name="Test Scenario")
        session.add(scenario)
        session.commit()
        return scenario

    @pytest.fixture()
    def sample_content(self, session):
        """
        Creates a scenario that comes filled with sample content for each type
        :param session: An SQLAlchemy Session with the eflips-model schema
        :return: A :class:`Scenario` object
        """

        # Add a scenario
        scenario = Scenario(name="Test Scenario")
        session.add(scenario)

        # Add a temperature profile
        temperatures = Temperatures(
            scenario=scenario,
            name="Test Temperatures",
            use_only_time=False,
            datetimes=[
                datetime(2020, 1, 1, 0, 0, 0, tzinfo=timezone.utc),
                datetime(2020, 1, 2, 0, 0, 0, tzinfo=timezone.utc),
            ],
            data=[20, 20],
        )

        session.add(temperatures)

        # Add a vehicle type with a battery type
        vehicle_type = VehicleType(
            scenario=scenario,
            name="Test Vehicle Type",
            battery_capacity=100,
            charging_curve=[[0, 150], [1, 150]],
            opportunity_charging_capable=True,
            consumption=1,
        )
        session.add(vehicle_type)
        battery_type = BatteryType(
            scenario=scenario, specific_mass=100, chemistry="LFP"
        )
        session.add(battery_type)
        vehicle_type.battery_type = battery_type

        # Add a vehicle type without a battery type
        vehicle_type = VehicleType(
            scenario=scenario,
            name="Test Vehicle Type 2",
            battery_capacity=100,
            charging_curve=[[0, 150], [1, 150]],
            opportunity_charging_capable=True,
            consumption=1,
        )
        session.add(vehicle_type)

        # Add a vehicle type with a consumption table
        vehicle_type = VehicleType(
            scenario=scenario,
            name="Test Vehicle Type 2",
            battery_capacity=100,
            charging_curve=[[0, 150], [1, 150]],
            opportunity_charging_capable=True,
            empty_mass=1000,
            allowed_mass=2000,
        )
        vehicle_class = VehicleClass(
            scenario=scenario,
            name="Consumption lut from Test Vehicle Type 2",
            vehicle_types=[vehicle_type],
        )
        session.add(vehicle_class)
        consumption = ConsumptionLut.from_vehicle_type(vehicle_type, vehicle_class)
        session.add(consumption)
        session.add(vehicle_type)

        session.flush()

        # Add a VehicleClass
        vehicle_class = VehicleClass(
            scenario=scenario,
            name="Test Vehicle Class",
            vehicle_types=[vehicle_type],
        )
        session.add(vehicle_class)

        # Add a vehicle
        vehicle = Vehicle(
            scenario=scenario,
            vehicle_type=vehicle_type,
            name="Test Vehicle",
            name_short="TV",
        )
        session.add(vehicle)

        line = Line(
            scenario=scenario,
            name="Test Line",
            name_short="TL",
        )
        session.add(line)

        stop_1 = Station(
            scenario=scenario,
            name="Test Station 1",
            name_short="TS1",
            geom=from_shape(Point(0, 0, 0), srid=4326),
            is_electrified=False,
        )
        session.add(stop_1)

        stop_2 = Station(
            scenario=scenario,
            name="Test Station 2",
            name_short="TS2",
            geom=from_shape(Point(1, 0, 0), srid=4326),
            is_electrified=False,
        )
        session.add(stop_2)

        stop_3 = Station(
            scenario=scenario,
            name="Test Station 3",
            name_short="TS3",
            geom=from_shape(Point(2, 0, 0), srid=4326),
            is_electrified=False,
        )

        route_1 = Route(
            scenario=scenario,
            name="Test Route 1",
            name_short="TR1",
            departure_station=stop_1,
            arrival_station=stop_3,
            line=line,
            distance=1000,
        )
        assocs = [
            AssocRouteStation(
                scenario=scenario, station=stop_1, route=route_1, elapsed_distance=0
            ),
            AssocRouteStation(
                scenario=scenario, station=stop_2, route=route_1, elapsed_distance=500
            ),
            AssocRouteStation(
                scenario=scenario, station=stop_3, route=route_1, elapsed_distance=1000
            ),
        ]
        route_1.assoc_route_stations = assocs
        session.add(route_1)

        route_2 = Route(
            scenario=scenario,
            name="Test Route 2",
            name_short="TR2",
            departure_station=stop_3,
            arrival_station=stop_1,
            line=line,
            distance=1000,
        )
        assocs = [
            AssocRouteStation(
                scenario=scenario, station=stop_3, route=route_2, elapsed_distance=0
            ),
            AssocRouteStation(
                scenario=scenario, station=stop_2, route=route_2, elapsed_distance=500
            ),
            AssocRouteStation(
                scenario=scenario, station=stop_1, route=route_2, elapsed_distance=1000
            ),
        ]
        route_2.assoc_route_stations = assocs
        session.add(route_2)

        # Add the schedule objects
        first_departure = datetime(
            year=2020, month=1, day=1, hour=12, minute=0, second=0, tzinfo=timezone.utc
        )
        interval = timedelta(minutes=30)
        duration = timedelta(minutes=20)
        trips = []

        rotation = Rotation(
            scenario=scenario,
            trips=trips,
            vehicle_type=vehicle_type,
            allow_opportunity_charging=False,
        )
        session.add(rotation)

        for i in range(15):
            # forward
            trips.append(
                Trip(
                    scenario=scenario,
                    route=route_1,
                    trip_type=TripType.PASSENGER,
                    departure_time=first_departure + 2 * i * interval,
                    arrival_time=first_departure + 2 * i * interval + duration,
                    rotation=rotation,
                )
            )
            stop_times = [
                StopTime(
                    scenario=scenario,
                    station=stop_1,
                    arrival_time=first_departure + 2 * i * interval,
                ),
                StopTime(
                    scenario=scenario,
                    station=stop_2,
                    arrival_time=first_departure
                    + 2 * i * interval
                    + timedelta(minutes=5),
                ),
                StopTime(
                    scenario=scenario,
                    station=stop_3,
                    arrival_time=first_departure + 2 * i * interval + duration,
                ),
            ]
            trips[-1].stop_times = stop_times

            # backward
            trips.append(
                Trip(
                    scenario=scenario,
                    route=route_2,
                    trip_type=TripType.PASSENGER,
                    departure_time=first_departure + (2 * i + 1) * interval,
                    arrival_time=first_departure + (2 * i + 1) * interval + duration,
                    rotation=rotation,
                )
            )
            stop_times = [
                StopTime(
                    scenario=scenario,
                    station=stop_3,
                    arrival_time=first_departure + (2 * i + 1) * interval,
                ),
                StopTime(
                    scenario=scenario,
                    station=stop_2,
                    arrival_time=first_departure
                    + (2 * i + 1) * interval
                    + timedelta(minutes=5),
                ),
                StopTime(
                    scenario=scenario,
                    station=stop_1,
                    arrival_time=first_departure + (2 * i + 1) * interval + duration,
                ),
            ]
            trips[-1].stop_times = stop_times
        session.add_all(trips)

        # Create a simple depot

        depot = Depot(
            scenario=scenario, name="Test Depot", name_short="TD", station=stop_1
        )
        session.add(depot)

        # Create plan

        plan = Plan(scenario=scenario, name="Test Plan")
        session.add(plan)

        depot.default_plan = plan

        # Create area
        area = Area(
            scenario=scenario,
            name="Test Area",
            depot=depot,
            area_type=AreaType.LINE,
            capacity=6,
            row_count=1,
        )
        session.add(area)

        area.vehicle_type = vehicle_type

        # Create processes
        clean = Process(
            name="Clean",
            scenario=scenario,
            dispatchable=False,
            duration=timedelta(minutes=30),
        )

        charging = Process(
            name="Charging",
            scenario=scenario,
            dispatchable=False,
            electric_power=150,
        )

        session.add(clean)
        session.add(charging)

        area.processes.append(clean)
        area.processes.append(charging)

        assocs = [
            AssocPlanProcess(scenario=scenario, process=clean, plan=plan, ordinal=1),
            AssocPlanProcess(scenario=scenario, process=charging, plan=plan, ordinal=2),
        ]
        session.add_all(assocs)

        session.commit()
        return scenario

    @pytest.fixture()
    def session(self):
        """
        Creates a session with the eflips-model schema
        NOTE: THIS DELETE ALL DATA IN THE DATABASE
        :return: an SQLAlchemy Session with the eflips-model schema
        """
        url = os.environ["DATABASE_URL"]
        engine = create_engine(
            url, echo=False
        )  # Change echo to True to see SQL queries
        Base.metadata.drop_all(engine)
        setup_database(engine)
        session = Session(bind=engine)
        yield session
        session.close()


class TestScenario(TestGeneral):
    def test_create_scenario(self, session):
        scenario = Scenario(name="Test Scenario")
        session.add(scenario)
        session.flush()
        session.commit()
        assert scenario.id == 1
        assert scenario.name == "Test Scenario"
        assert scenario.created is not None
        assert scenario.finished is None
        assert scenario.simba_options is not None
        assert isinstance(scenario.simba_options, dict)

    def test_copy_scenario(self, session, sample_content):
        # Find the associations between plans and processes
        assoc_plan_processes = (
            session.query(AssocPlanProcess)
            .filter(AssocPlanProcess.scenario == sample_content)
            .order_by(AssocPlanProcess.ordinal)
            .all()
        )

        assert len(assoc_plan_processes) == 2
        # Remember the name of each plan and process
        plan_process_map = []
        for assoc_plan_process in assoc_plan_processes:
            plan_process_map.append(
                {
                    "plan": assoc_plan_process.plan.name,
                    "process": assoc_plan_process.process.name,
                    "ordinal": assoc_plan_process.ordinal,
                }
            )

        # Snapshot original in-memory state before cloning
        original_trip_ids = {t.id for t in sample_content.trips}
        original_rotation_ids = {r.id for r in sample_content.rotations}
        original_route_ids = {r.id for r in sample_content.routes}
        original_vehicle_type_ids = {vt.id for vt in sample_content.vehicle_types}

        original_rotation_trip_ids = {
            r.id: [t.id for t in sorted(r.trips, key=lambda t: t.departure_time)]
            for r in sample_content.rotations
        }
        original_trip_stop_time_ids = {
            t.id: {st.id for st in t.stop_times} for t in sample_content.trips
        }
        original_vehicle_type_vehicle_class_ids = {
            vt.id: {vc.id for vc in vt.vehicle_classes}
            for vt in sample_content.vehicle_types
        }
        original_route_assoc_ids = {
            r.id: {a.id for a in r.assoc_route_stations} for r in sample_content.routes
        }

        cloned_scenario = sample_content.clone(session)

        # In-memory: original rotations and their trips are unchanged
        for rotation in sample_content.rotations:
            assert rotation.scenario_id == sample_content.id
            assert rotation.id in original_rotation_ids
            actual_trip_ids = [
                t.id for t in sorted(rotation.trips, key=lambda t: t.departure_time)
            ]
            assert actual_trip_ids == original_rotation_trip_ids[rotation.id]

        # In-memory: original trips and their stop_times are unchanged
        for trip in sample_content.trips:
            assert trip.scenario_id == sample_content.id
            assert trip.id in original_trip_ids
            assert {st.id for st in trip.stop_times} == original_trip_stop_time_ids[
                trip.id
            ]

        # In-memory: original vehicle_types and their vehicle_classes are unchanged
        for vehicle_type in sample_content.vehicle_types:
            assert vehicle_type.scenario_id == sample_content.id
            assert vehicle_type.id in original_vehicle_type_ids
            assert {
                vc.id for vc in vehicle_type.vehicle_classes
            } == original_vehicle_type_vehicle_class_ids[vehicle_type.id]

        # In-memory: original routes and their assoc_route_stations are unchanged
        for route in sample_content.routes:
            assert route.scenario_id == sample_content.id
            assert route.id in original_route_ids
            assert {
                a.id for a in route.assoc_route_stations
            } == original_route_assoc_ids[route.id]

        # In-memory: cloned rotations have correct non-empty trips (verifies expire() worked)
        for rotation in cloned_scenario.rotations:
            assert rotation.scenario_id == cloned_scenario.id
            assert len(rotation.trips) > 0
            for trip in rotation.trips:
                assert trip.scenario_id == cloned_scenario.id
                assert trip.id not in original_trip_ids

        # In-memory: cloned trips have correct non-empty stop_times
        for trip in cloned_scenario.trips:
            assert trip.scenario_id == cloned_scenario.id
            assert len(trip.stop_times) > 0
            for stop_time in trip.stop_times:
                assert stop_time.scenario_id == cloned_scenario.id

        # In-memory: cloned vehicle_types have correct vehicle_classes
        total_original_vc_count = sum(
            len(ids) for ids in original_vehicle_type_vehicle_class_ids.values()
        )
        total_cloned_vc_count = sum(
            len(vt.vehicle_classes) for vt in cloned_scenario.vehicle_types
        )
        assert total_cloned_vc_count == total_original_vc_count
        for vehicle_type in cloned_scenario.vehicle_types:
            assert vehicle_type.scenario_id == cloned_scenario.id
            assert vehicle_type.id not in original_vehicle_type_ids
            for vc in vehicle_type.vehicle_classes:
                assert vc.scenario_id == cloned_scenario.id

        # In-memory: cloned routes have correct non-empty assoc_route_stations
        for route in cloned_scenario.routes:
            assert route.scenario_id == cloned_scenario.id
            assert route.id not in original_route_ids
            assert len(route.assoc_route_stations) > 0
            for assoc in route.assoc_route_stations:
                assert assoc.scenario_id == cloned_scenario.id

        # Make sure that all links are also pointing back to the cloned scenario
        assert cloned_scenario.id == 2
        for vehicle_type in cloned_scenario.vehicle_types:
            assert vehicle_type.scenario == cloned_scenario
            if vehicle_type.battery_type is not None:
                assert vehicle_type.battery_type.scenario == cloned_scenario

        for battery_type in cloned_scenario.battery_types:
            assert battery_type.scenario == cloned_scenario

        # Check the plan process associations
        assoc_plan_processes = (
            session.query(AssocPlanProcess)
            .filter(AssocPlanProcess.scenario == cloned_scenario)
            .order_by(AssocPlanProcess.ordinal)
            .all()
        )

        assert len(assoc_plan_processes) == 2
        new_plan_process_map = []
        for assoc_plan_process in assoc_plan_processes:
            new_plan_process_map.append(
                {
                    "plan": assoc_plan_process.plan.name,
                    "process": assoc_plan_process.process.name,
                    "ordinal": assoc_plan_process.ordinal,
                }
            )

        assert plan_process_map == new_plan_process_map

        # Also check, that the old scenario is still intact
        # Find the associations between plans and processes
        assoc_plan_processes = (
            session.query(AssocPlanProcess)
            .filter(AssocPlanProcess.scenario == sample_content)
            .order_by(AssocPlanProcess.ordinal)
            .all()
        )

        assert len(assoc_plan_processes) == 2
        # Remember the name of each plan and process
        old_plan_process_map = []
        for assoc_plan_process in assoc_plan_processes:
            old_plan_process_map.append(
                {
                    "plan": assoc_plan_process.plan.name,
                    "process": assoc_plan_process.process.name,
                    "ordinal": assoc_plan_process.ordinal,
                }
            )
        assert plan_process_map == old_plan_process_map

        # Make sure the StopTimes are also cloned
        assert (
            session.query(StopTime).filter(StopTime.scenario == sample_content).count()
            == 90
        )
        assert (
            session.query(StopTime).filter(StopTime.scenario == cloned_scenario).count()
            == 90
        )
        for stop_time in session.query(StopTime).filter(
            StopTime.scenario == cloned_scenario
        ):
            assert stop_time.scenario == cloned_scenario
            assert stop_time.trip.scenario == cloned_scenario
            assert stop_time.station.scenario == cloned_scenario

        # Make sure the rotation - trip are correctly cloned

        old_rotations = (
            session.query(Rotation).filter(Rotation.scenario == sample_content).all()
        )
        cloned_rotations = (
            session.query(Rotation).filter(Rotation.scenario == cloned_scenario).all()
        )
        old_rotations.sort(key=lambda r: r.trips[0].departure_time)
        cloned_rotations.sort(key=lambda r: r.trips[0].departure_time)
        for old_rotation, cloned_rotation in zip(old_rotations, cloned_rotations):
            for old_trip, cloned_trip in zip(old_rotation.trips, cloned_rotation.trips):
                assert old_trip.departure_time == cloned_trip.departure_time
                assert old_trip.arrival_time == cloned_trip.arrival_time
                assert old_trip.trip_type == cloned_trip.trip_type
                assert old_trip.scenario_id == sample_content.id
                assert cloned_trip.scenario_id == cloned_scenario.id

        # Make sure the new depot's station entry points to the cloned scenario
        # And the old depot's station entry points to the old scenario
        for depot in session.query(Depot):
            assert depot.scenario_id == depot.station.scenario_id

    def test_delete_scenario(self, session, sample_content):
        session.delete(sample_content)
        session.commit()
        assert session.query(Scenario).count() == 0
        assert session.query(VehicleType).count() == 0
        assert session.query(BatteryType).count() == 0

    def test_delete_child_scenario(self, session, sample_content):
        cloned_scenario = sample_content.clone(session)
        assert session.query(Scenario).count() == 2
        assert session.query(VehicleType).count() == 6
        assert session.query(BatteryType).count() == 2
        assert session.query(StopTime).count() == 180
        session.delete(cloned_scenario)
        session.commit()
        assert session.query(Scenario).count() == 1
        assert session.query(VehicleType).count() == 3
        assert session.query(BatteryType).count() == 1
        assert session.query(StopTime).count() == 90

    def test_delete_parent_scenario(self, session, sample_content):
        cloned_scenario = sample_content.clone(session)
        assert session.query(Scenario).count() == 2
        assert session.query(VehicleType).count() == 6
        assert session.query(BatteryType).count() == 2
        assert session.query(StopTime).count() == 180

        # For some reason, we need to commit the child scenario first
        session.commit()
        session.delete(sample_content)

        assert session.query(Scenario).count() == 1
        assert session.query(VehicleType).count() == 3
        assert session.query(BatteryType).count() == 1
        assert session.query(StopTime).count() == 90

    def test_create_scenario_with_parent(self, session):
        parent = Scenario(name="Parent Scenario")
        session.add(parent)
        session.commit()
        scenario = Scenario(name="Child Scenario", parent=parent)
        session.add(scenario)
        session.commit()
        assert scenario.id == 2
        assert scenario.name == "Child Scenario"
        assert scenario.created is not None
        assert scenario.finished is None
        assert scenario.simba_options is not None
        assert isinstance(scenario.simba_options, dict)
        assert scenario.parent == parent
        assert scenario.parent_id == 1
        assert parent.children == [scenario]

    def test_select_rotations(self, session, sample_content):
        orig_len_rot = len(sample_content.rotations)

        sample_content.select_rotations(
            session,
            datetime(
                year=2020,
                month=1,
                day=1,
                hour=12,
                minute=0,
                second=0,
                tzinfo=timezone.utc,
            ),
            time_window=timedelta(minutes=700),
        )

        rotations = session.query(Rotation).count()

        # No rotations should be selected as the time window is too short
        assert rotations < orig_len_rot

        session.rollback()

        sample_content.select_rotations(
            session,
            datetime(
                year=2020,
                month=1,
                day=1,
                hour=12,
                minute=0,
                second=0,
                tzinfo=timezone.utc,
            ),
            time_window=timedelta(minutes=900),
        )

        rotations = session.query(Rotation).count()

        # All rotations should be selected as the time window is long enough
        assert rotations == orig_len_rot

    def test_select_rotations_without_providing_timezone(self, session, sample_content):
        with pytest.raises(ValueError):
            sample_content.select_rotations(
                session,
                datetime(
                    year=2020,
                    month=1,
                    day=1,
                    hour=12,
                    minute=0,
                    second=0,
                ),
                time_window=timedelta(minutes=700),
            )


class TestVehicleType(TestGeneral):
    def test_create_vehicle_type(self, session, scenario):
        # Create a simple vehicle type, with only the required fields
        vehicle_type = VehicleType(
            name="Test Vehicle Type",
            scenario=scenario,
            battery_capacity=100,
            charging_curve=[[0, 150], [1, 150]],
            opportunity_charging_capable=True,
            consumption=1,
        )
        session.add(vehicle_type)
        session.commit()

        # Create one with all fields
        battery_type = BatteryType(
            scenario=scenario, specific_mass=100, chemistry="LFP"
        )
        vehicle_type = VehicleType(
            name="Test Vehicle Type",
            scenario=scenario,
            battery_type=battery_type,
            battery_capacity=100,
            battery_capacity_reserve=10,
            charging_curve=[[0, 150], [1, 150]],
            v2g_curve=[[0, 150], [1, 150]],
            charging_efficiency=0.9,
            opportunity_charging_capable=True,
            minimum_charging_power=10,
            length=10,
            width=10,
            height=10,
            empty_mass=12000,
            consumption=1,
            tco_parameters={
                "procurement": 350.0,
                "lifetime": 6,
                "cost_escalation_factor": -0.03,
            },
            energy_source=EnergySource.BATTERY_ELECTRIC,
        )
        session.add(vehicle_type)
        session.commit()

    def test_create_vehicle_type_energy_source(self, session, scenario):
        # Test each enum value round-trips correctly
        for es in EnergySource:
            vehicle_type = VehicleType(
                name=f"Test {es.name}",
                scenario=scenario,
                battery_capacity=100,
                charging_curve=[[0, 150], [1, 150]],
                opportunity_charging_capable=True,
                consumption=1,
                energy_source=es,
            )
            session.add(vehicle_type)
            session.commit()

            loaded = session.get(VehicleType, vehicle_type.id)
            assert loaded.energy_source == es

        # Test default value (BATTERY_ELECTRIC) when not specified
        vehicle_type = VehicleType(
            name="Test Default Energy Source",
            scenario=scenario,
            battery_capacity=100,
            charging_curve=[[0, 150], [1, 150]],
            opportunity_charging_capable=True,
            consumption=1,
        )
        session.add(vehicle_type)
        session.commit()

        loaded = session.get(VehicleType, vehicle_type.id)
        assert loaded.energy_source == EnergySource.BATTERY_ELECTRIC

    def test_create_vehicle_type_invalid_battery_capacity(self, scenario, session):
        for battery_capacity in [-100, 0]:
            with pytest.raises(sqlalchemy.exc.IntegrityError):
                vehicle_type = VehicleType(
                    name="Test Vehicle Type",
                    scenario=scenario,
                    battery_capacity=battery_capacity,
                    charging_curve=[[0, 150], [1, 150]],
                    opportunity_charging_capable=True,
                    consumption=1,
                )
                session.add(vehicle_type)
                session.commit()
            session.rollback()

    def test_create_vehicle_type_invalid_battery_capacity_reserve(
        self, scenario, session
    ):
        with pytest.raises(sqlalchemy.exc.IntegrityError):
            vehicle_type = VehicleType(
                name="Test Vehicle Type",
                scenario=scenario,
                battery_capacity=100,
                battery_capacity_reserve=-10,
                charging_curve=[[0, 150], [1, 150]],
                opportunity_charging_capable=True,
                consumption=1,
            )
            session.add(vehicle_type)
            session.commit()
        session.rollback()

        # For reserve capacity, 0 is valid
        vehicle_type = VehicleType(
            name="Test Vehicle Type",
            scenario=scenario,
            battery_capacity=100,
            battery_capacity_reserve=0,
            charging_curve=[[0, 150], [1, 150]],
            opportunity_charging_capable=True,
            consumption=1,
        )
        session.add(vehicle_type)
        session.commit()

    def test_create_vehicle_type_invalid_charging_efficiency(self, scenario, session):
        for charging_efficiency in (-1, 0, 1.1):
            with pytest.raises(sqlalchemy.exc.IntegrityError):
                vehicle_type = VehicleType(
                    name="Test Vehicle Type",
                    scenario=scenario,
                    battery_capacity=100,
                    charging_curve=[[0, 150], [1, 150]],
                    charging_efficiency=charging_efficiency,
                    opportunity_charging_capable=True,
                    consumption=1,
                )
                session.add(vehicle_type)
                session.commit()
            session.rollback()

    def test_create_vehicle_type_invalid_minimum_charging_power(
        self, scenario, session
    ):
        with pytest.raises(sqlalchemy.exc.IntegrityError):
            vehicle_type = VehicleType(
                name="Test Vehicle Type",
                scenario=scenario,
                battery_capacity=100,
                charging_curve=[[0, 150], [1, 150]],
                opportunity_charging_capable=True,
                minimum_charging_power=-10,
                consumption=1,
            )
            session.add(vehicle_type)
            session.commit()

    def test_create_vehicle_type_invalid_empty_weight(self, scenario, session):
        for empty_weight in (-100, 0):
            with pytest.raises(sqlalchemy.exc.IntegrityError):
                vehicle_type = VehicleType(
                    name="Test Vehicle Type",
                    scenario=scenario,
                    battery_capacity=100,
                    charging_curve=[[0, 150], [1, 150]],
                    opportunity_charging_capable=True,
                    empty_mass=empty_weight,
                    consumption=1,
                )
                session.add(vehicle_type)
                session.commit()
            session.rollback()


class TestBatteryType(TestGeneral):
    def test_create_battery_type(self, session, scenario):
        battery_type = BatteryType(
            scenario=scenario,
            specific_mass=100,
            chemistry="LFP",
            tco_parameters={
                "procurement": 350.0,
                "lifetime": 6,
                "cost_escalation_factor": -0.03,
            },
        )
        session.add(battery_type)
        session.commit()


class TestVehicleClass(TestGeneral):
    def test_create_vehicle_class(self, session, scenario):
        # Add a VehicleClass
        vehicle_class = VehicleClass(
            scenario=scenario,
            name="Test Vehicle Class",
        )
        session.add(vehicle_class)
        session.commit()

        # Add a vehicle type
        vehicle_type = VehicleType(
            scenario=scenario,
            name="Test Vehicle Type",
            battery_capacity=100,
            charging_curve=[[0, 150], [1, 150]],
            opportunity_charging_capable=True,
            consumption=1,
        )
        session.add(vehicle_type)

        vehicle_type.vehicle_classes.append(vehicle_class)
        session.commit()

        # Check the reverse relationship
        assert vehicle_class.vehicle_types == [vehicle_type]

        # Check the association table
        assert session.query(AssocVehicleTypeVehicleClass).count() == 1

    def test_vehicle_class_copy_scenarion(self, session, scenario):
        # Add a VehicleClass
        vehicle_class = VehicleClass(
            scenario=scenario,
            name="Test Vehicle Class",
        )
        session.add(vehicle_class)
        session.commit()

        # Add a vehicle type
        vehicle_type = VehicleType(
            scenario=scenario,
            name="Test Vehicle Type",
            battery_capacity=100,
            charging_curve=[[0, 150], [1, 150]],
            opportunity_charging_capable=True,
            consumption=1,
        )
        session.add(vehicle_type)

        vehicle_type.vehicle_classes.append(vehicle_class)
        session.commit()

        # Copy the scenario
        cloned_scenario = scenario.clone(session)
        session.commit()

        # Load the vehicle type and class in the new scenario
        cloned_vehicle_type = cloned_scenario.vehicle_types[0]
        cloned_vehicle_class = cloned_scenario.vehicle_classes[0]

        # Check the forward relationship
        assert cloned_vehicle_type.vehicle_classes == [cloned_vehicle_class]
        # Check the reverse relationship
        assert cloned_vehicle_class.vehicle_types == [cloned_vehicle_type]
        # Check the association table
        assert session.query(AssocVehicleTypeVehicleClass).count() == 2

        # Delete the parent scenario
        session.delete(scenario)
        session.commit()

        # Check the forward relationship
        assert cloned_vehicle_type.vehicle_classes == [cloned_vehicle_class]
        # Check the reverse relationship
        assert cloned_vehicle_class.vehicle_types == [cloned_vehicle_type]
        # Check the association table
        assert session.query(AssocVehicleTypeVehicleClass).count() == 1


class TestEvent(TestGeneral):
    def test_create_driving_event_simple(self, session, sample_content):
        # Create a driving event on the first trip
        event = Event(
            scenario=session.query(Scenario).first(),
            trip=session.query(Trip).first(),
            vehicle_type=session.query(VehicleType).first(),
            event_type=EventType.DRIVING,
            time_start=session.query(Trip).first().departure_time,
            time_end=session.query(Trip).first().arrival_time,
            soc_start=0.5,
            soc_end=0.5,
        )
        session.add(event)
        session.commit()

    def test_create_charging_opportunity(self, session, sample_content):
        event = Event(
            scenario=session.query(Scenario).first(),
            station=session.query(Station).first(),
            subloc_no=1,
            vehicle_type=session.query(VehicleType).first(),
            event_type=EventType.CHARGING_OPPORTUNITY,
            time_start=session.query(Trip).first().departure_time,
            time_end=session.query(Trip).first().arrival_time,
            soc_start=0.5,
            soc_end=0.5,
        )
        session.add(event)
        session.commit()

    def test_create_invalid_event_type_combination(self, session, sample_content):
        # At a station it can only be CHARGING_OPPORTUNITY
        for event_type in (
            EventType.DRIVING,
            EventType.CHARGING_DEPOT,
            EventType.SERVICE,
            EventType.PRECONDITIONING,
        ):
            event = Event(
                scenario=session.query(Scenario).first(),
                station=session.query(Station).first(),
                subloc_no=1,
                vehicle_type=session.query(VehicleType).first(),
                event_type=event_type,
                time_start=session.query(Trip).first().departure_time,
                time_end=session.query(Trip).first().arrival_time,
                soc_start=0.5,
                soc_end=0.5,
            )
            session.add(event)
            with pytest.raises(sqlalchemy.exc.IntegrityError):
                session.commit()
            session.rollback()

        # At a trip it can only be DRIVING
        for event_type in (
            EventType.CHARGING_OPPORTUNITY,
            EventType.CHARGING_DEPOT,
            EventType.SERVICE,
            EventType.STANDBY_DEPARTURE,
            EventType.PRECONDITIONING,
        ):
            event = Event(
                scenario=session.query(Scenario).first(),
                trip=session.query(Trip).first(),
                vehicle_type=session.query(VehicleType).first(),
                event_type=event_type,
                time_start=session.query(Trip).first().departure_time,
                time_end=session.query(Trip).first().arrival_time,
                soc_start=0.5,
                soc_end=0.5,
            )
            session.add(event)
            with pytest.raises(sqlalchemy.exc.IntegrityError):
                session.commit()
            session.rollback()

        # At a depot's area it can only be CHARGING_DEPOT, SERVICE, STANDBY_DEPARTURE or PRECONDITIONING
        for event_type in (
            EventType.DRIVING,
            EventType.CHARGING_OPPORTUNITY,
        ):
            event = Event(
                scenario=session.query(Scenario).first(),
                area=session.query(Area).first(),
                vehicle_type=session.query(VehicleType).first(),
                event_type=event_type,
                time_start=session.query(Trip).first().departure_time,
                time_end=session.query(Trip).first().arrival_time,
            )
            session.add(event)
            with pytest.raises(sqlalchemy.exc.IntegrityError):
                session.commit()
            session.rollback()

    def test_create_charging_depot(self, session, sample_content):
        # Find the charging process
        charging_process = (
            session.query(Process)
            .filter(Process.electric_power > 0)
            .filter(Process.duration == None)
            .first()
        )

        event = Event(
            scenario=session.query(Scenario).first(),
            area=charging_process.areas[0],
            station_id=charging_process.areas[0].depot.station_id,
            vehicle_type=session.query(VehicleType).first(),
            event_type=EventType.CHARGING_DEPOT,
            subloc_no=1,
            soc_start=0.5,
            soc_end=0.5,
            time_start=session.query(Trip).first().departure_time,
            time_end=session.query(Trip).first().arrival_time,
        )
        session.add(event)
        session.commit()

    def test_create_overlapping_events_should_work(self, session, sample_content):
        # Overlapping events for the same type are allowed, since that may very well be different vehicles
        event_1 = Event(
            scenario=session.query(Scenario).first(),
            station=session.query(Station).first(),
            subloc_no=1,
            vehicle_type=session.query(VehicleType).first(),
            event_type=EventType.CHARGING_OPPORTUNITY,
            time_start=session.query(Trip).first().departure_time,
            time_end=session.query(Trip).first().arrival_time,
            soc_start=0.5,
            soc_end=0.5,
        )

        event_2 = Event(
            scenario=session.query(Scenario).first(),
            station=session.query(Station).first(),
            subloc_no=1,
            vehicle_type=session.query(VehicleType).first(),
            event_type=EventType.CHARGING_OPPORTUNITY,
            time_start=session.query(Trip).first().arrival_time - timedelta(minutes=10),
            time_end=session.query(Trip).first().arrival_time + timedelta(minutes=10),
            soc_start=0.5,
            soc_end=0.5,
        )

        session.add(event_1)
        session.add(event_2)
        session.commit()

    def test_create_truly_overlapping_events(self, session, sample_content):
        if session.bind.engine.dialect.name == "sqlite":
            pytest.skip("SQLite does not support this type of constraint")
        # Creating an event which ends after the next event starts should not be allowed
        event_1 = Event(
            scenario=session.query(Scenario).first(),
            station=session.query(Station).first(),
            subloc_no=1,
            vehicle_type=session.query(VehicleType).first(),
            vehicle=session.query(Vehicle).first(),
            event_type=EventType.CHARGING_OPPORTUNITY,
            time_start=session.query(Trip).first().departure_time,
            time_end=session.query(Trip).first().arrival_time,
            soc_start=0.5,
            soc_end=0.5,
        )

        event_2 = Event(
            scenario=session.query(Scenario).first(),
            station=session.query(Station).first(),
            subloc_no=1,
            vehicle_type=session.query(VehicleType).first(),
            vehicle=session.query(Vehicle).first(),
            event_type=EventType.CHARGING_OPPORTUNITY,
            time_start=session.query(Trip).first().arrival_time - timedelta(minutes=10),
            time_end=session.query(Trip).first().arrival_time + timedelta(minutes=10),
            soc_start=0.5,
            soc_end=0.5,
        )

        session.add(event_1)
        session.add(event_2)

        with pytest.raises(sqlalchemy.exc.IntegrityError):
            session.commit()
        session.rollback()

        # Also create an event wholly contained within another event
        event_1 = Event(
            scenario=session.query(Scenario).first(),
            station=session.query(Station).first(),
            subloc_no=1,
            vehicle_type=session.query(VehicleType).first(),
            vehicle=session.query(Vehicle).first(),
            event_type=EventType.CHARGING_OPPORTUNITY,
            time_start=session.query(Trip).first().departure_time,
            time_end=session.query(Trip).first().arrival_time,
            soc_start=0.5,
            soc_end=0.5,
        )

        event_2 = Event(
            scenario=session.query(Scenario).first(),
            station=session.query(Station).first(),
            subloc_no=1,
            vehicle_type=session.query(VehicleType).first(),
            vehicle=session.query(Vehicle).first(),
            event_type=EventType.CHARGING_OPPORTUNITY,
            time_start=session.query(Trip).first().departure_time
            + timedelta(minutes=1),
            time_end=session.query(Trip).first().arrival_time - timedelta(minutes=1),
            soc_start=0.5,
            soc_end=0.5,
        )

        session.add(event_1)
        session.add(event_2)

        with pytest.raises(sqlalchemy.exc.IntegrityError):
            session.commit()
        session.rollback()

    def test_create_overlapping_events(self, session, sample_content):
        if session.bind.engine.dialect.name == "sqlite":
            pytest.skip("SQLite does not support this type of constraint")
        # Creating an event with its start time being exactly the same as the end time of another event should not be allowed
        event_1 = Event(
            scenario=session.query(Scenario).first(),
            station=session.query(Station).first(),
            subloc_no=1,
            vehicle_type=session.query(VehicleType).first(),
            vehicle=session.query(Vehicle).first(),
            event_type=EventType.CHARGING_OPPORTUNITY,
            time_start=session.query(Trip).first().departure_time,
            time_end=session.query(Trip).first().arrival_time,
            soc_start=0.5,
            soc_end=0.5,
        )

        event_2 = Event(
            scenario=session.query(Scenario).first(),
            station=session.query(Station).first(),
            subloc_no=1,
            vehicle_type=session.query(VehicleType).first(),
            vehicle=session.query(Vehicle).first(),
            event_type=EventType.CHARGING_OPPORTUNITY,
            time_start=session.query(Trip).first().arrival_time,
            time_end=session.query(Trip).first().arrival_time + timedelta(minutes=10),
            soc_start=0.5,
            soc_end=0.5,
        )

        session.add(event_1)
        session.add(event_2)
        session.commit()

        # Howeever, if we move the end of the first event forward by even one microsecond, it should not be allowed
        event_3 = Event(
            scenario=session.query(Scenario).first(),
            station=session.query(Station).first(),
            subloc_no=1,
            vehicle_type=session.query(VehicleType).first(),
            vehicle=session.query(Vehicle).first(),
            event_type=EventType.CHARGING_OPPORTUNITY,
            time_start=session.query(Trip).first().departure_time,
            time_end=session.query(Trip).first().arrival_time
            + timedelta(microseconds=1),
            soc_start=0.5,
            soc_end=0.5,
        )

        event_4 = Event(
            scenario=session.query(Scenario).first(),
            station=session.query(Station).first(),
            subloc_no=1,
            vehicle_type=session.query(VehicleType).first(),
            vehicle=session.query(Vehicle).first(),
            event_type=EventType.CHARGING_OPPORTUNITY,
            time_start=session.query(Trip).first().arrival_time,
            time_end=session.query(Trip).first().arrival_time + timedelta(minutes=10),
            soc_start=0.5,
            soc_end=0.5,
        )

        session.add(event_3)
        session.add(event_4)
        with pytest.raises(sqlalchemy.exc.IntegrityError):
            session.commit()

    def test_create_negative_event(self, session, sample_content):
        # An event with a negative duration should not be allowed
        event_1 = Event(
            scenario=session.query(Scenario).first(),
            station=session.query(Station).first(),
            subloc_no=1,
            vehicle_type=session.query(VehicleType).first(),
            vehicle=session.query(Vehicle).first(),
            event_type=EventType.CHARGING_OPPORTUNITY,
            time_start=session.query(Trip).first().arrival_time,
            time_end=session.query(Trip).first().departure_time,
            soc_start=0.5,
            soc_end=0.5,
        )
        session.add(event_1)
        with pytest.raises(sqlalchemy.exc.IntegrityError):
            session.commit()

    def test_create_zero_event(self, session, sample_content):
        # An event with a negative duration should not be allowed
        event_1 = Event(
            scenario=session.query(Scenario).first(),
            station=session.query(Station).first(),
            subloc_no=1,
            vehicle_type=session.query(VehicleType).first(),
            vehicle=session.query(Vehicle).first(),
            event_type=EventType.CHARGING_OPPORTUNITY,
            time_start=session.query(Trip).first().arrival_time,
            time_end=session.query(Trip).first().arrival_time,
            soc_start=0.5,
            soc_end=0.5,
        )
        session.add(event_1)
        with pytest.raises(sqlalchemy.exc.IntegrityError):
            session.commit()

    def test_create_driving_event_fractional_start(self, session, sample_content):
        with pytest.warns(ConsistencyWarning):
            event = Event(
                scenario=session.query(Scenario).first(),
                trip=session.query(Trip).first(),
                vehicle_type=session.query(VehicleType).first(),
                event_type=EventType.DRIVING,
                time_start=session.query(Trip).first().departure_time
                + timedelta(seconds=0.5),
                time_end=session.query(Trip).first().arrival_time,
                soc_start=0.5,
                soc_end=0.5,
            )
            session.add(event)
            session.commit()

    def test_create_driving_event_fractional_end(self, session, sample_content):
        with pytest.warns(ConsistencyWarning):
            event = Event(
                scenario=session.query(Scenario).first(),
                trip=session.query(Trip).first(),
                vehicle_type=session.query(VehicleType).first(),
                event_type=EventType.DRIVING,
                time_start=session.query(Trip).first().departure_time,
                time_end=session.query(Trip).first().arrival_time
                + timedelta(seconds=0.5),
                soc_start=0.5,
                soc_end=0.5,
            )
            session.add(event)
            session.commit()

    def test_create_driving_event_with_timeseries_invalid(
        self, session, sample_content
    ):
        event = Event(
            scenario=session.query(Scenario).first(),
            trip=session.query(Trip).first(),
            vehicle_type=session.query(VehicleType).first(),
            event_type=EventType.DRIVING,
            time_start=session.query(Trip).first().departure_time,
            time_end=session.query(Trip).first().arrival_time,
            soc_start=0.5,
            soc_end=0.5,
        )

        times = np.arange(event.time_start, event.time_end, timedelta(seconds=1))
        socs = np.linspace(event.soc_start, event.soc_end, len(times))

        event.timeseries = [(t, s) for t, s in zip(times, socs)]
        with pytest.raises(ValueError):
            session.add(event)
            session.commit()

    def test_create_driving_event_with_timeseries_too_early(
        self, session, sample_content
    ):
        event = Event(
            scenario=session.query(Scenario).first(),
            trip=session.query(Trip).first(),
            vehicle_type=session.query(VehicleType).first(),
            event_type=EventType.DRIVING,
            time_start=session.query(Trip).first().departure_time,
            time_end=session.query(Trip).first().arrival_time,
            soc_start=0.5,
            soc_end=0.5,
        )

        times = [
            (event.time_start - timedelta(seconds=1)).isoformat(),
            event.time_end.isoformat(),
        ]
        socs = [0.5, 0.5]

        event.timeseries = {"time": times, "soc": socs}

        with pytest.raises(ValueError):
            session.add(event)
            session.commit()

    def test_create_driving_event_with_timeseries_too_late(
        self, session, sample_content
    ):
        event = Event(
            scenario=session.query(Scenario).first(),
            trip=session.query(Trip).first(),
            vehicle_type=session.query(VehicleType).first(),
            event_type=EventType.DRIVING,
            time_start=session.query(Trip).first().departure_time,
            time_end=session.query(Trip).first().arrival_time,
            soc_start=0.5,
            soc_end=0.5,
        )

        times = [
            event.time_start.isoformat(),
            (event.time_end + timedelta(seconds=1)).isoformat(),
        ]
        socs = [0.5, 0.5]

        event.timeseries = {"time": times, "soc": socs}

        with pytest.raises(ValueError):
            session.add(event)
            session.commit()

    def test_create_driving_event_with_timeseries(self, session, sample_content):
        event = Event(
            scenario=session.query(Scenario).first(),
            trip=session.query(Trip).first(),
            vehicle_type=session.query(VehicleType).first(),
            event_type=EventType.DRIVING,
            time_start=session.query(Trip).first().departure_time,
            time_end=session.query(Trip).first().arrival_time,
            soc_start=0.5,
            soc_end=0.5,
        )

        times = [event.time_start.isoformat(), event.time_end.isoformat()]
        socs = [0.5, 0.5]

        event.timeseries = {"time": times, "soc": socs}

        session.add(event)
        session.commit()


class TestConsumptionLut(TestGeneral):
    def test_create_consumption_lut(self, session, scenario):
        # Create a vehicle type with required parameters for consumption LUT
        vehicle_type = VehicleType(
            scenario=scenario,
            name="Test Vehicle Type",
            battery_capacity=100,
            charging_curve=[[0, 150], [1, 150]],
            opportunity_charging_capable=True,
            empty_mass=1000,
            allowed_mass=2000,
        )
        session.add(vehicle_type)

        # Create a vehicle class
        vehicle_class = VehicleClass(
            scenario=scenario,
            name="Test Vehicle Class",
            vehicle_types=[vehicle_type],
        )
        session.add(vehicle_class)

        # Create consumption lut using from_vehicle_type
        consumption = ConsumptionLut.from_vehicle_type(vehicle_type, vehicle_class)
        session.add(consumption)
        session.commit()

        # Verify the consumption lut was created with expected values
        assert consumption.id is not None
        assert consumption.name == f"Empirical consumption for {vehicle_class.name}"
        assert consumption.scenario == scenario
        assert consumption.vehicle_class == vehicle_class
        assert isinstance(consumption.columns, list)
        assert len(consumption.columns) == 4  # incline, t_amb, level_of_loading, speed
        assert isinstance(consumption.data_points, list)
        assert isinstance(consumption.values, list)
        assert len(consumption.values) > 0

    def test_calc_consumption(self):
        # Test the consumption calculation function with representative values
        trip_distance = 10.0  # km
        temperature = 20.0  # °C
        mass = 15000.0  # kg
        duration = 30.0  # minutes

        consumption = ConsumptionLut.calc_consumption(
            trip_distance, temperature, mass, duration
        )

        # Verify the function returns a positive float value
        assert consumption > 0
        assert isinstance(consumption, float)

    def test_calc_consumption_temperature_effect(self):
        # Test that different temperatures affect consumption
        trip_distance = 10.0
        mass = 15000.0
        duration = 30.0

        # Test at different temperatures to check influence on consumption
        consumption_cold = ConsumptionLut.calc_consumption(
            trip_distance, -10.0, mass, duration
        )
        consumption_mild = ConsumptionLut.calc_consumption(
            trip_distance, 15.0, mass, duration
        )
        consumption_hot = ConsumptionLut.calc_consumption(
            trip_distance, 35.0, mass, duration
        )

        # Verify heating/cooling influences consumption
        # For both cold and hot temperatures, consumption should be higher than at mild temperature
        assert consumption_cold != consumption_mild
        assert consumption_hot != consumption_mild

    def test_table_generator(self, session, scenario):
        # Create a vehicle type with required parameters
        vehicle_type = VehicleType(
            scenario=scenario,
            name="Test Vehicle Type",
            battery_capacity=100,
            charging_curve=[[0, 150], [1, 150]],
            opportunity_charging_capable=True,
            empty_mass=1000,
            allowed_mass=2000,
        )
        session.add(vehicle_type)
        session.commit()

        # Generate a consumption table
        df = ConsumptionLut.table_generator(vehicle_type)

        # Verify the dataframe has the expected structure
        assert ConsumptionLut.INCLINE in df.columns
        assert ConsumptionLut.T_AMB in df.columns
        assert ConsumptionLut.LEVEL_OF_LOADING in df.columns
        assert ConsumptionLut.SPEED in df.columns
        assert ConsumptionLut.CONSUMPTION in df.columns

        # Check that the table has the expected number of rows (11x11x11x5 combinations:
        # 11 temperatures, 11 speeds, 11 loadings, 5 inclines).
        assert len(df) == 11 * 11 * 11 * 5

        # The incline axis must include both downhill and uphill, with five
        # distinct values evenly spanning -10 % to +10 %.
        unique_inclines = sorted(df[ConsumptionLut.INCLINE].unique())
        assert len(unique_inclines) == 5
        assert unique_inclines[0] < 0
        assert unique_inclines[-1] > 0

    def test_table_generator_mass_matches_calc_consumption(self, session, scenario):
        # Regression test for the level-of-loading -> mass conversion in
        # table_generator(): at level_of_loading == 0 the table must use
        # empty_mass, and at level_of_loading == 1 it must use allowed_mass,
        # not the payload span (allowed_mass - empty_mass).
        empty_mass = 12000.0
        allowed_mass = 12000.0 + 70 * 68
        vehicle_type = VehicleType(
            scenario=scenario,
            name="Test Vehicle Type",
            battery_capacity=100,
            charging_curve=[[0, 150], [1, 150]],
            opportunity_charging_capable=True,
            empty_mass=empty_mass,
            allowed_mass=allowed_mass,
        )
        session.add(vehicle_type)
        session.commit()

        df = ConsumptionLut.table_generator(vehicle_type)

        distance = 10  # matches the fixed distance used inside table_generator
        temperature = 10.0
        speed = 27.0
        duration = distance / speed * 60

        row_empty = df[
            (df[ConsumptionLut.INCLINE] == 0)
            & (df[ConsumptionLut.LEVEL_OF_LOADING] == 0)
            & (df[ConsumptionLut.T_AMB] == temperature)
            & (df[ConsumptionLut.SPEED] == speed)
        ]
        assert len(row_empty) == 1
        expected_empty = ConsumptionLut.calc_consumption(
            distance, temperature, empty_mass, duration
        )
        assert row_empty[ConsumptionLut.CONSUMPTION].iloc[0] == pytest.approx(
            expected_empty
        )

        row_full = df[
            (df[ConsumptionLut.INCLINE] == 0)
            & (df[ConsumptionLut.LEVEL_OF_LOADING] == 1)
            & (df[ConsumptionLut.T_AMB] == temperature)
            & (df[ConsumptionLut.SPEED] == speed)
        ]
        assert len(row_full) == 1
        expected_full = ConsumptionLut.calc_consumption(
            distance, temperature, allowed_mass, duration
        )
        assert row_full[ConsumptionLut.CONSUMPTION].iloc[0] == pytest.approx(
            expected_full
        )

    def test_table_generator_invalid_vehicle_type(self, session, scenario):
        # Create a vehicle type without empty_mass and allowed_mass
        vehicle_type = VehicleType(
            scenario=scenario,
            name="Test Vehicle Type",
            battery_capacity=100,
            charging_curve=[[0, 150], [1, 150]],
            opportunity_charging_capable=True,
        )
        session.add(vehicle_type)
        session.commit()

        # Verify that table_generator raises an error for invalid vehicle type
        with pytest.raises(ValueError, match="Vehicle type has no empty mass"):
            ConsumptionLut.table_generator(vehicle_type)

    def test_df_to_consumption_obj(self, session, scenario):
        # Create a vehicle class
        vehicle_class = VehicleClass(
            scenario=scenario,
            name="Test Vehicle Class",
        )
        session.add(vehicle_class)
        session.commit()

        # Create a simple dataframe with required columns
        import pandas as pd

        df = pd.DataFrame(
            {
                ConsumptionLut.INCLINE: [0.0, 0.0],
                ConsumptionLut.T_AMB: [20.0, 30.0],
                ConsumptionLut.LEVEL_OF_LOADING: [0.5, 0.7],
                ConsumptionLut.SPEED: [30.0, 40.0],
                ConsumptionLut.CONSUMPTION: [1.2, 1.5],
            }
        )

        # Create a consumption object from the dataframe
        consumption = ConsumptionLut.df_to_consumption_obj(df, scenario, vehicle_class)

        # Verify the consumption object was created with expected values
        assert consumption.scenario == scenario
        assert consumption.vehicle_class == vehicle_class
        assert len(consumption.data_points) == 2
        assert len(consumption.values) == 2
        assert consumption.values == [1.2, 1.5]

    def test_df_to_consumption_obj_with_ids(self, session, scenario):
        # Create a vehicle class
        vehicle_class = VehicleClass(
            scenario=scenario,
            name="Test Vehicle Class",
        )
        session.add(vehicle_class)
        session.commit()

        # Create a simple dataframe with required columns
        import pandas as pd

        df = pd.DataFrame(
            {
                ConsumptionLut.INCLINE: [0.0],
                ConsumptionLut.T_AMB: [20.0],
                ConsumptionLut.LEVEL_OF_LOADING: [0.5],
                ConsumptionLut.SPEED: [30.0],
                ConsumptionLut.CONSUMPTION: [1.2],
            }
        )

        # Create a consumption object using IDs instead of objects
        consumption = ConsumptionLut.df_to_consumption_obj(
            df, scenario.id, vehicle_class.id
        )

        # Verify the consumption object was created with expected values
        assert consumption.scenario_id == scenario.id
        assert consumption.vehicle_class_id == vehicle_class.id

        # Flushing must preserve the FK columns. Previously the constructor was
        # called with `scenario=None`/`vehicle_class=None` alongside the IDs,
        # which made SQLAlchemy overwrite the FK with NULL on flush.
        session.add(consumption)
        session.flush()
        assert consumption.scenario_id == scenario.id
        assert consumption.vehicle_class_id == vehicle_class.id

    def test_df_to_consumption_obj_invalid_inputs(self):
        # Create a simple dataframe
        import pandas as pd

        df = pd.DataFrame(
            {
                ConsumptionLut.INCLINE: [0.0],
                ConsumptionLut.T_AMB: [20.0],
                ConsumptionLut.LEVEL_OF_LOADING: [0.5],
                ConsumptionLut.SPEED: [30.0],
                ConsumptionLut.CONSUMPTION: [1.2],
            }
        )

        # Test with invalid scenario input
        with pytest.raises(
            ValueError,
            match="scenario_or_id must be either a Scenario object or an int",
        ):
            ConsumptionLut.df_to_consumption_obj(df, "invalid", 1)

        # Test with invalid vehicle_class input
        with pytest.raises(
            ValueError,
            match="vehicle_type_or_id must be either a VehicleType object or an int",
        ):
            ConsumptionLut.df_to_consumption_obj(df, 1, "invalid")

    def test_calc_consumption_slope_zero_default(self):
        # Omitting the incline argument must match passing incline=0.0 exactly.
        args = (10.0, 20.0, 15000.0, 30.0)
        assert ConsumptionLut.calc_consumption(
            *args
        ) == ConsumptionLut.calc_consumption(*args, 0.0)

    def test_calc_consumption_slope_uphill_increases(self):
        # Positive incline must raise consumption above the level-road baseline.
        baseline = ConsumptionLut.calc_consumption(10.0, 20.0, 15000.0, 30.0, 0.0)
        uphill = ConsumptionLut.calc_consumption(10.0, 20.0, 15000.0, 30.0, 0.05)
        assert uphill > baseline

    def test_calc_consumption_slope_downhill_decreases(self):
        # Negative incline must lower consumption below the level-road baseline.
        baseline = ConsumptionLut.calc_consumption(10.0, 20.0, 15000.0, 30.0, 0.0)
        downhill = ConsumptionLut.calc_consumption(10.0, 20.0, 15000.0, 30.0, -0.05)
        assert downhill < baseline

    def test_calc_consumption_slope_linear_in_incline(self):
        # The slope contribution is linear in incline.
        baseline = ConsumptionLut.calc_consumption(10.0, 20.0, 15000.0, 30.0, 0.0)
        c_x = ConsumptionLut.calc_consumption(10.0, 20.0, 15000.0, 30.0, 0.02)
        c_2x = ConsumptionLut.calc_consumption(10.0, 20.0, 15000.0, 30.0, 0.04)
        assert c_2x - baseline == pytest.approx(2.0 * (c_x - baseline), abs=1e-9)

    def test_calc_consumption_slope_scales_with_mass(self):
        # Doubling mass roughly doubles the slope coefficient. Mass also enters
        # the Ji w1 term, so we isolate the slope contribution by subtracting the
        # zero-incline baseline at each mass.
        light_baseline = ConsumptionLut.calc_consumption(10.0, 20.0, 7500.0, 30.0, 0.0)
        light_uphill = ConsumptionLut.calc_consumption(10.0, 20.0, 7500.0, 30.0, 0.05)
        heavy_baseline = ConsumptionLut.calc_consumption(10.0, 20.0, 15000.0, 30.0, 0.0)
        heavy_uphill = ConsumptionLut.calc_consumption(10.0, 20.0, 15000.0, 30.0, 0.05)

        light_delta = light_uphill - light_baseline
        heavy_delta = heavy_uphill - heavy_baseline
        assert heavy_delta == pytest.approx(2.0 * light_delta, rel=1e-6)

    def test_calc_consumption_slope_matches_physics(self):
        # The uphill and downhill slope contributions must equal the pure
        # potential energy m * g * incline / 3600 (kWh/km), scaled by the
        # drivetrain/battery efficiencies documented above
        # ConsumptionLut.ETA_UPHILL.
        trip_distance = 10.0
        mass = 15000.0
        incline = 0.05
        gravity = 9.81
        baseline = ConsumptionLut.calc_consumption(trip_distance, 20.0, mass, 30.0, 0.0)

        uphill = ConsumptionLut.calc_consumption(
            trip_distance, 20.0, mass, 30.0, incline
        )
        expected_uphill_delta = (
            mass * gravity * incline / 3600.0
        ) / ConsumptionLut.ETA_UPHILL
        assert uphill - baseline == pytest.approx(expected_uphill_delta, abs=1e-9)

        downhill = ConsumptionLut.calc_consumption(
            trip_distance, 20.0, mass, 30.0, -incline
        )
        expected_downhill_delta = (
            mass
            * gravity
            * -incline
            / 3600.0
            * ConsumptionLut.ETA_RECUPERATION
            * ConsumptionLut.ETA_BATTERY_CHARGE
        )
        assert baseline - downhill == pytest.approx(-expected_downhill_delta, abs=1e-9)


class TestTemperatures(TestGeneral):
    def test_datetimes_round_trip_as_utc_instants(self, session, scenario):
        # Datetimes with any offset come back as the same instants, timezone-aware, on both backends
        berlin = timezone(timedelta(hours=1))
        written = [
            datetime(2023, 1, 1, 1, 0, 0, tzinfo=berlin),
            datetime(2023, 1, 1, 13, 30, 15, 250000, tzinfo=berlin),
        ]
        temperatures = Temperatures(
            scenario=scenario,
            name="Round trip",
            use_only_time=False,
            datetimes=written,
            data=[1.0, 2.0],
        )
        session.add(temperatures)
        session.commit()
        session.expire_all()

        loaded = session.get(Temperatures, temperatures.id)
        assert loaded.datetimes == written
        assert all(dt.tzinfo is not None for dt in loaded.datetimes)
        assert loaded.datetimes[1].microsecond == 250000

    def test_datetimes_are_stored_as_json_on_sqlite(self, session, scenario):
        if session.bind.engine.dialect.name != "sqlite":
            pytest.skip("Only SQLite stores the datetimes as JSON text")
        temperatures = Temperatures(
            scenario=scenario,
            name="Stored as JSON",
            use_only_time=True,
            datetimes=[
                datetime(2023, 1, 1, 1, 0, 0, tzinfo=timezone(timedelta(hours=1)))
            ],
            data=[1.0],
        )
        session.add(temperatures)
        session.commit()

        stored = session.execute(
            sqlalchemy.text("SELECT datetimes FROM Temperatures WHERE id = :id"),
            {"id": temperatures.id},
        ).scalar_one()
        assert stored == '["2023-01-01T00:00:00+00:00"]'

    def test_naive_datetimes_are_rejected_on_sqlite(self, session, scenario):
        if session.bind.engine.dialect.name != "sqlite":
            pytest.skip(
                "PostgreSQL interprets naive datetimes in the session time zone"
            )
        temperatures = Temperatures(
            scenario=scenario,
            name="Naive",
            use_only_time=True,
            datetimes=[datetime(2023, 1, 1, 0, 0, 0)],
            data=[1.0],
        )
        session.add(temperatures)
        with pytest.raises(sqlalchemy.exc.StatementError, match="timezone-aware"):
            session.commit()
        session.rollback()

    def test_mismatched_array_lengths_on_both_backends(self, session, scenario):
        # Same as test_mismatched_array_lengths, but SQLite now has the check too
        temperatures = Temperatures(
            scenario=scenario,
            name="Mismatched Arrays",
            use_only_time=True,
            datetimes=[
                datetime(2023, 1, 1, 0, 0, 0, tzinfo=timezone.utc),
                datetime(2023, 1, 1, 12, 0, 0, tzinfo=timezone.utc),
            ],
            data=[5.0, 15.0, 10.0],
        )
        session.add(temperatures)
        with pytest.raises(sqlalchemy.exc.IntegrityError):
            session.commit()
        session.rollback()

    def test_create_temperatures(self, session, scenario):
        # Create a Temperatures object
        temperatures = Temperatures(
            scenario=scenario,
            name="Test Temperatures",
            use_only_time=True,
            datetimes=[
                datetime(2023, 1, 1, 0, 0, 0, tzinfo=timezone.utc),
                datetime(2023, 1, 1, 12, 0, 0, tzinfo=timezone.utc),
                datetime(2023, 1, 1, 23, 59, 59, tzinfo=timezone.utc),
            ],
            data=[5.0, 15.0, 10.0],
        )
        session.add(temperatures)
        session.commit()

        # Verify the temperatures object was created with expected values
        assert temperatures.id is not None
        assert temperatures.name == "Test Temperatures"
        assert temperatures.scenario == scenario
        assert temperatures.use_only_time is True
        assert len(temperatures.datetimes) == 3
        assert len(temperatures.data) == 3
        assert temperatures.data == [5.0, 15.0, 10.0]

    def test_create_temperatures_with_multiple_days(self, session, scenario):
        # Create a Temperatures object with data for multiple days
        temperatures = Temperatures(
            scenario=scenario,
            name="Multiple Days Temperatures",
            use_only_time=False,
            datetimes=[
                datetime(2023, 1, 1, 12, 0, 0, tzinfo=timezone.utc),
                datetime(2023, 1, 2, 12, 0, 0, tzinfo=timezone.utc),
                datetime(2023, 1, 3, 12, 0, 0, tzinfo=timezone.utc),
            ],
            data=[5.0, 6.0, 7.0],
        )
        session.add(temperatures)
        session.commit()

        # Verify the temperatures object was created with expected values
        assert temperatures.id is not None
        assert temperatures.use_only_time is False
        assert len(temperatures.datetimes) == 3
        assert len(temperatures.data) == 3

        # Check that dates span multiple days
        assert temperatures.datetimes[0].date() != temperatures.datetimes[1].date()

    def test_mismatched_array_lengths(self, session, scenario):
        if session.bind.engine.dialect.name == "sqlite":
            pytest.skip("SQLite does not support this type of constraint")
        # Attempt to create a Temperatures object with mismatched array lengths
        # This should now raise an IntegrityError due to the CheckConstraint
        temperatures = Temperatures(
            scenario=scenario,
            name="Mismatched Arrays",
            use_only_time=True,
            datetimes=[
                datetime(2023, 1, 1, 0, 0, 0, tzinfo=timezone.utc),
                datetime(2023, 1, 1, 12, 0, 0, tzinfo=timezone.utc),
            ],
            data=[5.0, 15.0, 10.0],  # One more value than datetimes
        )
        session.add(temperatures)

        # Verify that this raises an IntegrityError due to the CheckConstraint
        with pytest.raises(sqlalchemy.exc.IntegrityError):
            session.commit()
        session.rollback()

        # Now create a valid Temperatures object with matching array lengths
        temperatures = Temperatures(
            scenario=scenario,
            name="Matching Arrays",
            use_only_time=True,
            datetimes=[
                datetime(2023, 1, 1, 0, 0, 0, tzinfo=timezone.utc),
                datetime(2023, 1, 1, 12, 0, 0, tzinfo=timezone.utc),
            ],
            data=[5.0, 15.0],  # Same length as datetimes
        )
        session.add(temperatures)
        session.commit()

        # Verify the object was created successfully
        assert len(temperatures.datetimes) == 2
        assert len(temperatures.data) == 2

    def test_unique_constraint(self, session, scenario):
        # Test that there can only be one Temperatures object with a given ID per scenario
        # This is enforced by the UniqueConstraint("scenario_id", "id")
        # But since ID is auto-generated, we can't directly test this by creating two with same ID

        # Create first temperatures object
        temp1 = Temperatures(
            scenario=scenario,
            name="First Temperature",
            use_only_time=True,
            datetimes=[datetime(2023, 1, 1, 12, 0, 0, tzinfo=timezone.utc)],
            data=[10.0],
        )
        session.add(temp1)
        session.commit()

        # Create second temperatures object with same name (should work)
        temp2 = Temperatures(
            scenario=scenario,
            name="First Temperature",  # Same name is allowed
            use_only_time=True,
            datetimes=[datetime(2023, 1, 1, 12, 0, 0, tzinfo=timezone.utc)],
            data=[15.0],
        )
        session.add(temp2)
        session.commit()

        # Both should have different IDs
        assert temp1.id != temp2.id

    def test_scenario_relationship(self, session, scenario):
        # Test the bidirectional relationship between Scenario and Temperatures
        temp = Temperatures(
            scenario=scenario,
            name="Test Temperature",
            use_only_time=True,
            datetimes=[datetime(2023, 1, 1, 12, 0, 0, tzinfo=timezone.utc)],
            data=[10.0],
        )
        session.add(temp)
        session.commit()

        # Verify the relationship from Temperatures to Scenario
        assert temp.scenario == scenario

        # Verify the relationship from Scenario to Temperatures
        assert temp in scenario.temperatures

        # Test cascading delete
        session.delete(scenario)
        session.commit()

        # Verify the temperature object was also deleted
        assert session.query(Temperatures).count() == 0
