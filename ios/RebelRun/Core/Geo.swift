import CoreLocation
import Foundation

enum Geo {
    static let earthRadius = 6_371_008.8

    static func haversine(_ lat1: Double, _ lon1: Double, _ lat2: Double, _ lon2: Double) -> Double {
        let p1 = lat1 * .pi / 180, p2 = lat2 * .pi / 180
        let dp = p2 - p1, dl = (lon2 - lon1) * .pi / 180
        let a = pow(sin(dp / 2), 2) + cos(p1) * cos(p2) * pow(sin(dl / 2), 2)
        return 2 * earthRadius * asin(min(1, sqrt(a)))
    }

    /// Google encoded-polyline decoder (precision 5), as used by the server for routes.
    static func decodePolyline(_ encoded: String, precision: Double = 5) -> [CLLocationCoordinate2D] {
        let bytes = Array(encoded.utf8)
        let factor = pow(10, precision)
        var out: [CLLocationCoordinate2D] = []
        var index = 0, lat = 0, lon = 0
        while index < bytes.count {
            var vals = [0, 0]
            for k in 0..<2 {
                var shift = 0, result = 0, b = 0
                repeat {
                    guard index < bytes.count else { return out }
                    b = Int(bytes[index]) - 63
                    index += 1
                    result |= (b & 0x1f) << shift
                    shift += 5
                } while b >= 0x20
                vals[k] = (result & 1) != 0 ? ~(result >> 1) : result >> 1
            }
            lat += vals[0]
            lon += vals[1]
            out.append(CLLocationCoordinate2D(latitude: Double(lat) / factor, longitude: Double(lon) / factor))
        }
        return out
    }

    /// Projects coordinates into a w×h box (equirectangular, aspect-correct) for thumbnails.
    static func project(_ coords: [CLLocationCoordinate2D], w: Double, h: Double, pad: Double = 6) -> [CGPoint] {
        guard !coords.isEmpty else { return [] }
        let lat0 = coords.map(\.latitude).reduce(0, +) / Double(coords.count) * .pi / 180
        let xs = coords.map { $0.longitude * cos(lat0) }
        let ys = coords.map(\.latitude)
        let minX = xs.min()!, maxX = xs.max()!, minY = ys.min()!, maxY = ys.max()!
        let spanX = max(maxX - minX, 1e-9), spanY = max(maxY - minY, 1e-9)
        let scale = min((w - pad * 2) / spanX, (h - pad * 2) / spanY)
        let offX = (w - spanX * scale) / 2, offY = (h - spanY * scale) / 2
        return coords.indices.map { CGPoint(x: offX + (xs[$0] - minX) * scale, y: h - (offY + (ys[$0] - minY) * scale)) }
    }
}
